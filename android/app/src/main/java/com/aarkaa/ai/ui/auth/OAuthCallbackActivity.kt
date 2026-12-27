package com.aarkaa.ai.ui.auth

import android.content.Context
import android.content.Intent
import android.os.Bundle
import android.widget.Toast
import androidx.activity.ComponentActivity
import com.aarkaa.ai.AarkaaApplication
import com.aarkaa.ai.ui.MainActivity

class OAuthCallbackActivity : ComponentActivity() {

    companion object {
        const val OAUTH_STATE_PREFS = "aarka_oauth_state"
        const val KEY_PENDING_STATE = "pending_oauth_state"
        private val JWT_REGEX = Regex("^[A-Za-z0-9_-]+\\.[A-Za-z0-9_-]+\\.[A-Za-z0-9_-]+$")
    }

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)

        val uri = intent?.data
        if (intent?.action == Intent.ACTION_VIEW && uri != null && uri.scheme == "aarkaai" && uri.host == "auth-callback") {
            val prefs = getSharedPreferences(OAUTH_STATE_PREFS, Context.MODE_PRIVATE)
            val expectedState = prefs.getString(KEY_PENDING_STATE, null)
            val returnedState = uri.getQueryParameter("state")
            // Always clear pending state after one attempt (replay protection)
            prefs.edit().remove(KEY_PENDING_STATE).apply()

            if (expectedState.isNullOrEmpty() || returnedState.isNullOrEmpty() || expectedState != returnedState) {
                Toast.makeText(this, "Invalid or expired OAuth state.", Toast.LENGTH_LONG).show()
                finish()
                return
            }

            val token = uri.getQueryParameter("token")
            val userId = uri.getQueryParameter("user_id")
            val name = uri.getQueryParameter("name")

            if (!token.isNullOrEmpty() && JWT_REGEX.matches(token)) {
                AarkaaApplication.instance.tokenManager.saveTokens(
                    accessToken = token,
                    refreshToken = null,
                    userId = userId,
                    name = name
                )
                Toast.makeText(this, "Signed in as " + (name ?: "User"), Toast.LENGTH_SHORT).show()

                val mainIntent = Intent(this, MainActivity::class.java).apply {
                    flags = Intent.FLAG_ACTIVITY_NEW_TASK or Intent.FLAG_ACTIVITY_CLEAR_TASK
                }
                startActivity(mainIntent)
                finish()
                return
            }
        }

        Toast.makeText(this, "Authentication failed or was cancelled.", Toast.LENGTH_LONG).show()
        finish()
    }
}
