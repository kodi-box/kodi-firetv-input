package com.kodi.firetvinput

import android.app.Activity
import android.content.Context
import android.content.Intent
import android.os.Bundle
import android.os.Handler
import android.os.Looper
import android.view.KeyEvent
import android.view.inputmethod.EditorInfo
import android.view.inputmethod.InputMethodManager
import org.json.JSONObject
import java.net.HttpURLConnection
import java.net.URL
import java.util.concurrent.Executors
import java.util.concurrent.atomic.AtomicBoolean

/**
 * Minimal Fire TV native input host launched by Kodi's service.firetv.input addon.
 *
 * Uses an invisible EditText on an opaque dark backdrop so Fire TV's single native keyboard
 * (with Alexa voice dictation and Fire TV's built-in QR phone typing) is the ONLY popup on screen.
 */
class InputActivity : Activity() {

    private lateinit var etInput: BackAwareEditText

    private var serverPort: Int = 8765
    private var sessionToken: String = ""
    private var imeRequested = false
    private val finished = AtomicBoolean(false)
    private val ioExecutor = Executors.newSingleThreadExecutor()
    private val pollExecutor = Executors.newSingleThreadExecutor()
    private val mainHandler = Handler(Looper.getMainLooper())

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        setContentView(R.layout.activity_input)

        etInput = findViewById(R.id.etInput)

        bindFromIntent(intent)
        setupListeners()
        startSessionPolling()
    }

    override fun onNewIntent(newIntent: Intent?) {
        super.onNewIntent(newIntent)
        if (newIntent != null) {
            setIntent(newIntent)
            finished.set(false)
            imeRequested = false
            bindFromIntent(newIntent)
        }
    }

    override fun onWindowFocusChanged(hasFocus: Boolean) {
        super.onWindowFocusChanged(hasFocus)
        if (hasFocus && !imeRequested && !finished.get()) {
            imeRequested = true
            showFireTvKeyboard()
        }
    }

    private fun showFireTvKeyboard() {
        etInput.requestFocus()
        etInput.post {
            val imm = getSystemService(Context.INPUT_METHOD_SERVICE) as? InputMethodManager
            val shown = imm?.showSoftInput(etInput, InputMethodManager.SHOW_FORCED) ?: false
            if (!shown) {
                etInput.postDelayed({
                    if (!finished.get()) {
                        etInput.requestFocus()
                        imm?.showSoftInput(etInput, InputMethodManager.SHOW_FORCED)
                    }
                }, 180)
            }
        }
    }

    private fun bindFromIntent(intent: Intent?) {
        val uri = intent?.data
        serverPort = uri?.getQueryParameter("port")?.toIntOrNull() ?: 8765
        sessionToken = uri?.getQueryParameter("token") ?: ""
        val heading = uri?.getQueryParameter("heading").orEmpty().ifBlank {
            getString(R.string.default_heading)
        }
        val initialText = uri?.getQueryParameter("text").orEmpty()

        // Put Kodi's heading in the EditText hint so Fire TV's native keyboard shows it directly
        etInput.hint = heading
        etInput.setText(initialText)
        etInput.setSelection(initialText.length)
        etInput.requestFocus()
    }

    private fun setupListeners() {
        etInput.onImeBack = { cancelAndClose() }

        etInput.setOnEditorActionListener { _, actionId, event ->
            if (actionId == EditorInfo.IME_ACTION_PREVIOUS) {
                cancelAndClose()
                return@setOnEditorActionListener true
            }
            val isSubmitAction = actionId == EditorInfo.IME_ACTION_SEARCH ||
                actionId == EditorInfo.IME_ACTION_DONE ||
                actionId == EditorInfo.IME_ACTION_GO ||
                actionId == EditorInfo.IME_ACTION_NEXT ||
                (event != null && event.keyCode == KeyEvent.KEYCODE_ENTER && event.action == KeyEvent.ACTION_UP)
            if (isSubmitAction) {
                // Allow Fire TV's IME a brief moment to finish committing composing text before reading
                etInput.postDelayed({ submitAndClose() }, 60)
                true
            } else {
                false
            }
        }
    }

    override fun onBackPressed() {
        cancelAndClose()
    }

    private fun hideKeyboard() {
        val imm = getSystemService(Context.INPUT_METHOD_SERVICE) as? InputMethodManager
        imm?.hideSoftInputFromWindow(etInput.windowToken, 0)
    }

    private fun submitAndClose() {
        if (!finished.compareAndSet(false, true)) return
        val text = etInput.text?.toString() ?: ""
        hideKeyboard()
        postToKodiAndFinish("/submit", JSONObject().apply {
            put("token", sessionToken)
            put("text", text)
            put("done", true)
        })
    }

    private fun cancelAndClose() {
        if (!finished.compareAndSet(false, true)) return
        hideKeyboard()
        postToKodiAndFinish("/cancel", JSONObject().apply {
            put("token", sessionToken)
        })
    }

    /**
     * Delivers the result to Kodi's local HTTP server BEFORE calling finish(),
     * preventing Android from killing/suspending the POST before Kodi receives it.
     */
    private fun postToKodiAndFinish(path: String, body: JSONObject) {
        val port = serverPort
        ioExecutor.execute {
            try {
                val conn = (URL("http://127.0.0.1:$port$path").openConnection() as HttpURLConnection).apply {
                    requestMethod = "POST"
                    connectTimeout = 1500
                    readTimeout = 1500
                    doOutput = true
                    setRequestProperty("Content-Type", "application/json; charset=utf-8")
                }
                conn.outputStream.use { os ->
                    os.write(body.toString().toByteArray(Charsets.UTF_8))
                }
                conn.responseCode
                conn.disconnect()
            } catch (_: Exception) {
                // Kodi service may have closed already
            } finally {
                mainHandler.post {
                    finish()
                    overridePendingTransition(0, 0)
                }
            }
        }
    }

    private fun startSessionPolling() {
        pollExecutor.execute {
            while (!finished.get() && !isFinishing) {
                try {
                    Thread.sleep(450)
                    if (finished.get() || isFinishing) break
                    val url = URL("http://127.0.0.1:$serverPort/status?t=$sessionToken")
                    val conn = (url.openConnection() as HttpURLConnection).apply {
                        requestMethod = "GET"
                        connectTimeout = 1000
                        readTimeout = 1000
                    }
                    if (conn.responseCode == 200) {
                        val text = conn.inputStream.bufferedReader().use { it.readText() }
                        val json = JSONObject(text)
                        if (!json.optBoolean("active", true)) {
                            if (finished.compareAndSet(false, true)) {
                                mainHandler.post {
                                    hideKeyboard()
                                    finish()
                                    overridePendingTransition(0, 0)
                                }
                            }
                            conn.disconnect()
                            break
                        }
                    }
                    conn.disconnect()
                } catch (_: Exception) {
                    // Ignore transient polling errors
                }
            }
        }
    }

    override fun onDestroy() {
        finished.set(true)
        ioExecutor.shutdown()
        pollExecutor.shutdownNow()
        super.onDestroy()
    }
}
