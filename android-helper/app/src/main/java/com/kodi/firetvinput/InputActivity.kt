package com.kodi.firetvinput

import android.app.Activity
import android.content.Context
import android.content.Intent
import android.os.Bundle
import android.os.Handler
import android.os.Looper
import android.view.KeyEvent
import android.view.View
import android.view.inputmethod.EditorInfo
import android.view.inputmethod.InputMethodManager
import android.widget.Button
import android.widget.EditText
import android.widget.ImageView
import android.widget.LinearLayout
import android.widget.TextView
import org.json.JSONObject
import java.net.HttpURLConnection
import java.net.URL
import java.util.concurrent.Executors
import java.util.concurrent.atomic.AtomicBoolean

/**
 * Translucent Fire TV native input overlay launched by Kodi's service.firetv.input addon.
 *
 * Uses a standard Android EditText so Fire TV automatically provides:
 *  - Fire TV native on-screen keyboard
 *  - Fire TV remote D-pad / Select / Back / media keys
 *  - Fire TV Voice Remote dictation (hold Alexa/Mic button)
 *  - Fire TV Mobile App keyboard prompt
 * Alongside a Fire TV-style QR code for instant phone typing/speaking.
 */
class InputActivity : Activity() {

    private lateinit var tvHeading: TextView
    private lateinit var etInput: EditText
    private lateinit var btnSubmit: Button
    private lateinit var btnClear: Button
    private lateinit var btnCancel: Button
    private lateinit var qrPanel: LinearLayout
    private lateinit var ivQr: ImageView
    private lateinit var tvQrUrl: TextView

    private var serverPort: Int = 8765
    private var sessionToken: String = ""
    private val finished = AtomicBoolean(false)
    private val ioExecutor = Executors.newSingleThreadExecutor()
    private val pollExecutor = Executors.newSingleThreadExecutor()
    private val mainHandler = Handler(Looper.getMainLooper())

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        setContentView(R.layout.activity_input)

        tvHeading = findViewById(R.id.tvHeading)
        etInput = findViewById(R.id.etInput)
        btnSubmit = findViewById(R.id.btnSubmit)
        btnClear = findViewById(R.id.btnClear)
        btnCancel = findViewById(R.id.btnCancel)
        qrPanel = findViewById(R.id.qrPanel)
        ivQr = findViewById(R.id.ivQr)
        tvQrUrl = findViewById(R.id.tvQrUrl)

        bindFromIntent(intent)
        setupListeners()
        startSessionPolling()
    }

    override fun onNewIntent(newIntent: Intent?) {
        super.onNewIntent(newIntent)
        if (newIntent != null) {
            setIntent(newIntent)
            finished.set(false)
            bindFromIntent(newIntent)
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
        val qrUrl = uri?.getQueryParameter("qr").orEmpty()
        val showQr = (uri?.getQueryParameter("show_qr") ?: "1") != "0"

        tvHeading.text = heading
        etInput.setText(initialText)
        etInput.setSelection(initialText.length)

        if (showQr && qrUrl.isNotBlank()) {
            qrPanel.visibility = View.VISIBLE
            tvQrUrl.text = qrUrl.substringBefore("?")
            try {
                ivQr.setImageBitmap(QrCodeGenerator.createBitmap(qrUrl, scale = 8, border = 2))
            } catch (_: Exception) {
                qrPanel.visibility = View.GONE
            }
        } else {
            qrPanel.visibility = View.GONE
        }

        // Focus EditText and immediately pop up Fire TV's native keyboard
        etInput.requestFocus()
        etInput.postDelayed({
            val imm = getSystemService(Context.INPUT_METHOD_SERVICE) as? InputMethodManager
            imm?.showSoftInput(etInput, InputMethodManager.SHOW_IMPLICIT)
        }, 120)
    }

    private fun setupListeners() {
        etInput.setOnEditorActionListener { _, actionId, event ->
            val isSubmitAction = actionId == EditorInfo.IME_ACTION_SEARCH ||
                actionId == EditorInfo.IME_ACTION_DONE ||
                actionId == EditorInfo.IME_ACTION_GO ||
                actionId == EditorInfo.IME_ACTION_NEXT ||
                (event != null && event.keyCode == KeyEvent.KEYCODE_ENTER && event.action == KeyEvent.ACTION_DOWN)
            if (isSubmitAction) {
                submitAndClose()
                true
            } else {
                false
            }
        }

        etInput.setOnKeyListener { _, keyCode, event ->
            if (event.action == KeyEvent.ACTION_DOWN) {
                when (keyCode) {
                    KeyEvent.KEYCODE_ENTER,
                    KeyEvent.KEYCODE_NUMPAD_ENTER,
                    KeyEvent.KEYCODE_MEDIA_PLAY_PAUSE -> {
                        submitAndClose()
                        return@setOnKeyListener true
                    }
                }
            }
            false
        }

        btnSubmit.setOnClickListener { submitAndClose() }
        btnClear.setOnClickListener {
            etInput.setText("")
            etInput.requestFocus()
        }
        btnCancel.setOnClickListener { cancelAndClose() }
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
        postToKodi("/submit", JSONObject().apply {
            put("token", sessionToken)
            put("text", text)
            put("done", true)
        })
        finish()
        overridePendingTransition(0, 0)
    }

    private fun cancelAndClose() {
        if (!finished.compareAndSet(false, true)) return
        hideKeyboard()
        postToKodi("/cancel", JSONObject().apply {
            put("token", sessionToken)
        })
        finish()
        overridePendingTransition(0, 0)
    }

    private fun postToKodi(path: String, body: JSONObject) {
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
            }
        }
    }

    /**
     * Polls Kodi's local status endpoint so if the user submits via the QR code on their phone,
     * this native Fire TV overlay automatically closes — matching Fire TV's native QR keyboard UX.
     */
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
