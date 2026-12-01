package com.ezchat.ezchat_client

import io.flutter.embedding.android.FlutterActivity
import io.flutter.embedding.engine.FlutterEngine
import io.flutter.plugin.common.MethodChannel

/**
 * EzChat 安卓主入口：注册原生全屏悬浮窗与 Android 14+ 全屏通知权限的 MethodChannel。
 */
class MainActivity : FlutterActivity() {
    companion object {
        private const val OVERLAY_CHANNEL = "com.ezchat.ezchat_client/overlay"
    }

    override fun configureFlutterEngine(flutterEngine: FlutterEngine) {
        super.configureFlutterEngine(flutterEngine)

        val channel = MethodChannel(
            flutterEngine.dartExecutor.binaryMessenger,
            OVERLAY_CHANNEL,
        )

        channel.setMethodCallHandler { call, result ->
            when (call.method) {
                "showUrgentOverlay" -> {
                    val senderId = call.argument<Int>("senderId") ?: 0
                    val senderName = call.argument<String>("senderName") ?: "好友"
                    val preview = call.argument<String>("preview") ?: ""
                    val reason = call.argument<String>("reason") ?: ""
                    val ok = UrgentOverlayManager.show(
                        context = applicationContext,
                        senderId = senderId,
                        senderName = senderName,
                        preview = preview,
                        reason = reason,
                        onOpenChat = { targetId ->
                            runOnUiThread {
                                channel.invokeMethod("onOpenChat", mapOf("senderId" to targetId))
                            }
                        },
                    )
                    result.success(ok)
                }

                "dismissUrgentOverlay" -> {
                    UrgentOverlayManager.dismiss()
                    result.success(true)
                }

                "canDrawOverlays" -> {
                    result.success(UrgentOverlayManager.canDrawOverlays(applicationContext))
                }

                "canUseFullScreenIntent" -> {
                    result.success(UrgentOverlayManager.canUseFullScreenIntent(applicationContext))
                }

                "openFullScreenIntentSettings" -> {
                    UrgentOverlayManager.openFullScreenIntentSettings(this)
                    result.success(true)
                }

                "getAppVersion" -> {
                    result.success(ApkUpdater.getAppVersion(applicationContext))
                }

                "getUpdateCacheDir" -> {
                    result.success(ApkUpdater.getUpdateCacheDir(applicationContext))
                }

                "installApk" -> {
                    val filePath = call.argument<String>("filePath") ?: ""
                    result.success(ApkUpdater.installApk(this, filePath))
                }

                else -> result.notImplemented()
            }
        }
    }
}
