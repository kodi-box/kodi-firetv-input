package com.kodi.firetvinput

import android.content.Context
import android.util.AttributeSet
import android.view.KeyEvent
import android.widget.EditText

/**
 * EditText that notifies the hosting Activity when Back is pressed while the Fire TV IME is open,
 * so dismissing the native Fire TV keyboard immediately closes the helper and returns to Kodi.
 */
class BackAwareEditText @JvmOverloads constructor(
    context: Context,
    attrs: AttributeSet? = null,
) : EditText(context, attrs) {

    var onImeBack: (() -> Unit)? = null

    override fun onKeyPreIme(keyCode: Int, event: KeyEvent?): Boolean {
        if (keyCode == KeyEvent.KEYCODE_BACK && event?.action == KeyEvent.ACTION_UP) {
            onImeBack?.invoke()
            return true
        }
        return super.onKeyPreIme(keyCode, event)
    }
}
