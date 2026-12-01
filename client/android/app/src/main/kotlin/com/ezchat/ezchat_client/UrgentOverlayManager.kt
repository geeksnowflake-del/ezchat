package com.ezchat.ezchat_client

import android.app.NotificationManager
import android.content.Context
import android.content.Intent
import android.graphics.Color
import android.graphics.PixelFormat
import android.graphics.Typeface
import android.graphics.drawable.GradientDrawable
import android.media.Ringtone
import android.media.RingtoneManager
import android.net.Uri
import android.os.Build
import android.os.Handler
import android.os.Looper
import android.os.VibrationEffect
import android.os.Vibrator
import android.os.VibratorManager
import android.provider.Settings
import android.util.TypedValue
import android.view.Gravity
import android.view.View
import android.view.WindowManager
import android.widget.Button
import android.widget.LinearLayout
import android.widget.ScrollView
import android.widget.TextView

/**
 * 安卓原生全屏悬浮窗强提醒管理器：
 * - 使用 WindowManager (TYPE_APPLICATION_OVERLAY) 在任何前台应用顶部硬覆盖全屏提醒；
 * - 同步播放闹钟/来电铃声与持续震动（最长 30 秒自动停止防耗电）；
 * - 点击“立即查看”自动收起悬浮窗、拉起 EzChat 主界面并回调 Dart 跳转到对应好友聊天页。
 */
object UrgentOverlayManager {
    private val mainHandler = Handler(Looper.getMainLooper())
    private var overlayView: View? = null
    private var windowManager: WindowManager? = null
    private var activeRingtone: Ringtone? = null
    private var activeVibrator: Vibrator? = null
    private var autoStopRunnable: Runnable? = null

    fun canDrawOverlays(context: Context): Boolean {
        return Settings.canDrawOverlays(context.applicationContext)
    }

    fun canUseFullScreenIntent(context: Context): Boolean {
        if (Build.VERSION.SDK_INT < 34) return true
        val nm = context.getSystemService(Context.NOTIFICATION_SERVICE) as? NotificationManager
        return nm?.canUseFullScreenIntent() ?: true
    }

    fun openFullScreenIntentSettings(context: Context) {
        if (Build.VERSION.SDK_INT >= 34) {
            try {
                val intent = Intent(
                    Settings.ACTION_MANAGE_APP_USE_FULL_SCREEN_INTENT,
                    Uri.parse("package:${context.packageName}")
                ).apply {
                    addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
                }
                context.startActivity(intent)
                return
            } catch (_: Exception) {
                // 部分定制 ROM 不支持该直达页时，优雅回退到应用详情页
            }
        }
        val fallback = Intent(
            Settings.ACTION_APPLICATION_DETAILS_SETTINGS,
            Uri.parse("package:${context.packageName}")
        ).apply {
            addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
        }
        context.startActivity(fallback)
    }

    /**
     * 在主线程弹出原生全屏悬浮窗；若无悬浮窗权限返回 false，交由系统通知兜底。
     */
    fun show(
        context: Context,
        senderId: Int,
        senderName: String,
        preview: String,
        reason: String,
        onOpenChat: (Int) -> Unit,
    ): Boolean {
        val appCtx = context.applicationContext
        if (!Settings.canDrawOverlays(appCtx)) {
            return false
        }

        mainHandler.post {
            dismissInternal()
            val wm = appCtx.getSystemService(Context.WINDOW_SERVICE) as WindowManager
            val view = buildOverlayView(
                context = appCtx,
                senderName = senderName,
                preview = preview,
                reason = reason,
                onDismiss = { dismissInternal() },
                onViewNow = {
                    dismissInternal()
                    bringAppToFront(appCtx)
                    if (senderId > 0) {
                        onOpenChat(senderId)
                    }
                },
            )

            val overlayType = if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) {
                WindowManager.LayoutParams.TYPE_APPLICATION_OVERLAY
            } else {
                @Suppress("DEPRECATION")
                WindowManager.LayoutParams.TYPE_PHONE
            }

            val params = WindowManager.LayoutParams(
                WindowManager.LayoutParams.MATCH_PARENT,
                WindowManager.LayoutParams.MATCH_PARENT,
                overlayType,
                WindowManager.LayoutParams.FLAG_LAYOUT_IN_SCREEN or
                    WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON,
                PixelFormat.TRANSLUCENT,
            ).apply {
                gravity = Gravity.CENTER
            }

            try {
                wm.addView(view, params)
                windowManager = wm
                overlayView = view
                startSoundAndVibration(appCtx)
            } catch (_: Exception) {
                dismissInternal()
            }
        }
        return true
    }

    fun dismiss() {
        mainHandler.post { dismissInternal() }
    }

    private fun dismissInternal() {
        stopSoundAndVibration()
        val view = overlayView
        val wm = windowManager
        if (view != null && wm != null) {
            try {
                wm.removeView(view)
            } catch (_: Exception) {
            }
        }
        overlayView = null
        windowManager = null
    }

    private fun startSoundAndVibration(context: Context) {
        stopSoundAndVibration()

        // 1. 播放系统闹钟/来电铃声
        try {
            val uri = RingtoneManager.getDefaultUri(RingtoneManager.TYPE_ALARM)
                ?: RingtoneManager.getDefaultUri(RingtoneManager.TYPE_RINGTONE)
                ?: RingtoneManager.getDefaultUri(RingtoneManager.TYPE_NOTIFICATION)
            val ringtone = RingtoneManager.getRingtone(context, uri)
            if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.P) {
                ringtone?.isLooping = true
            }
            ringtone?.play()
            activeRingtone = ringtone
        } catch (_: Exception) {
        }

        // 2. 持续规律震动
        try {
            val vibrator = if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.S) {
                val vm = context.getSystemService(Context.VIBRATOR_MANAGER_SERVICE) as? VibratorManager
                vm?.defaultVibrator
            } else {
                @Suppress("DEPRECATION")
                context.getSystemService(Context.VIBRATOR_SERVICE) as? Vibrator
            }
            val pattern = longArrayOf(0, 600, 400)
            if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) {
                vibrator?.vibrate(VibrationEffect.createWaveform(pattern, 0))
            } else {
                @Suppress("DEPRECATION")
                vibrator?.vibrate(pattern, 0)
            }
            activeVibrator = vibrator
        } catch (_: Exception) {
        }

        // 3. 安全保护：30 秒后自动停止响铃与震动，防止手机无人看管时一直耗电
        val stopper = Runnable { stopSoundAndVibration() }
        autoStopRunnable = stopper
        mainHandler.postDelayed(stopper, 30_000L)
    }

    private fun stopSoundAndVibration() {
        autoStopRunnable?.let { mainHandler.removeCallbacks(it) }
        autoStopRunnable = null
        try {
            activeRingtone?.stop()
        } catch (_: Exception) {
        }
        activeRingtone = null
        try {
            activeVibrator?.cancel()
        } catch (_: Exception) {
        }
        activeVibrator = null
    }

    private fun bringAppToFront(context: Context) {
        try {
            val intent = Intent(context, MainActivity::class.java).apply {
                addFlags(
                    Intent.FLAG_ACTIVITY_NEW_TASK or
                        Intent.FLAG_ACTIVITY_SINGLE_TOP or
                        Intent.FLAG_ACTIVITY_REORDER_TO_FRONT
                )
            }
            context.startActivity(intent)
        } catch (_: Exception) {
        }
    }

    private fun buildOverlayView(
        context: Context,
        senderName: String,
        preview: String,
        reason: String,
        onDismiss: () -> Unit,
        onViewNow: () -> Unit,
    ): View {
        fun dp(value: Int): Int = TypedValue.applyDimension(
            TypedValue.COMPLEX_UNIT_DIP,
            value.toFloat(),
            context.resources.displayMetrics,
        ).toInt()

        val root = LinearLayout(context).apply {
            orientation = LinearLayout.VERTICAL
            setBackgroundColor(Color.parseColor("#B91C1C"))
            setPadding(dp(26), dp(56), dp(26), dp(40))
            gravity = Gravity.CENTER_HORIZONTAL
        }

        val badge = TextView(context).apply {
            text = "紧急消息强提醒"
            setTextColor(Color.WHITE)
            setTextSize(TypedValue.COMPLEX_UNIT_SP, 28f)
            typeface = Typeface.DEFAULT_BOLD
            gravity = Gravity.CENTER
        }
        root.addView(badge)

        val subtitle = TextView(context).apply {
            text = "EzChat 重要来信 · 请及时处理"
            setTextColor(Color.parseColor("#FECACA"))
            setTextSize(TypedValue.COMPLEX_UNIT_SP, 14f)
            gravity = Gravity.CENTER
            setPadding(0, dp(8), 0, dp(28))
        }
        root.addView(subtitle)

        val cardBg = GradientDrawable().apply {
            setColor(Color.parseColor("#26FFFFFF"))
            cornerRadius = dp(16).toFloat()
            setStroke(dp(1), Color.parseColor("#55FFFFFF"))
        }

        val card = LinearLayout(context).apply {
            orientation = LinearLayout.VERTICAL
            background = cardBg
            setPadding(dp(20), dp(20), dp(20), dp(20))
        }

        val senderText = TextView(context).apply {
            text = "来自：$senderName"
            setTextColor(Color.WHITE)
            setTextSize(TypedValue.COMPLEX_UNIT_SP, 19f)
            typeface = Typeface.DEFAULT_BOLD
        }
        card.addView(senderText)

        val previewScroll = ScrollView(context).apply {
            layoutParams = LinearLayout.LayoutParams(
                LinearLayout.LayoutParams.MATCH_PARENT,
                LinearLayout.LayoutParams.WRAP_CONTENT,
            ).apply {
                topMargin = dp(14)
            }
        }
        val previewText = TextView(context).apply {
            text = preview.ifBlank { "你收到一条紧急消息" }
            setTextColor(Color.WHITE)
            setTextSize(TypedValue.COMPLEX_UNIT_SP, 18f)
            setLineSpacing(dp(4).toFloat(), 1.0f)
        }
        previewScroll.addView(previewText)
        card.addView(previewScroll)

        if (reason.isNotBlank()) {
            val reasonText = TextView(context).apply {
                text = "提醒摘要：$reason"
                setTextColor(Color.parseColor("#FEE2E2"))
                setTextSize(TypedValue.COMPLEX_UNIT_SP, 13f)
                setPadding(0, dp(14), 0, 0)
            }
            card.addView(reasonText)
        }

        root.addView(
            card,
            LinearLayout.LayoutParams(
                LinearLayout.LayoutParams.MATCH_PARENT,
                0,
                1f,
            ).apply {
                bottomMargin = dp(28)
            },
        )

        val btnRow = LinearLayout(context).apply {
            orientation = LinearLayout.HORIZONTAL
            gravity = Gravity.CENTER
        }

        val dismissBg = GradientDrawable().apply {
            setColor(Color.TRANSPARENT)
            cornerRadius = dp(12).toFloat()
            setStroke(dp(2), Color.WHITE)
        }
        val dismissBtn = Button(context).apply {
            text = "我知道了"
            setTextColor(Color.WHITE)
            setTextSize(TypedValue.COMPLEX_UNIT_SP, 16f)
            background = dismissBg
            isAllCaps = false
            setOnClickListener { onDismiss() }
        }

        val viewBg = GradientDrawable().apply {
            setColor(Color.WHITE)
            cornerRadius = dp(12).toFloat()
        }
        val viewBtn = Button(context).apply {
            text = "立即查看"
            setTextColor(Color.parseColor("#991B1B"))
            setTextSize(TypedValue.COMPLEX_UNIT_SP, 16f)
            typeface = Typeface.DEFAULT_BOLD
            background = viewBg
            isAllCaps = false
            setOnClickListener { onViewNow() }
        }

        btnRow.addView(
            dismissBtn,
            LinearLayout.LayoutParams(0, dp(52), 1f).apply { rightMargin = dp(12) },
        )
        btnRow.addView(
            viewBtn,
            LinearLayout.LayoutParams(0, dp(52), 1f).apply { leftMargin = dp(12) },
        )

        root.addView(
            btnRow,
            LinearLayout.LayoutParams(
                LinearLayout.LayoutParams.MATCH_PARENT,
                LinearLayout.LayoutParams.WRAP_CONTENT,
            ),
        )

        return root
    }
}
