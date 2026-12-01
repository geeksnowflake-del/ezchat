package com.ezchat.ezchat_client

import android.content.Context
import android.content.Intent
import android.content.pm.PackageManager
import android.net.Uri
import android.os.Build
import android.provider.Settings
import androidx.core.content.FileProvider
import java.io.File

/**
 * 安卓原生自更新辅助器：
 * - 读取本机真实 versionName / versionCode；
 * - 返回应用专属缓存目录供内置下载器保存 APK（无需存储权限）；
 * - 检查“允许安装未知应用”权限并通过 FileProvider 拉起系统覆盖安装界面。
 */
object ApkUpdater {
    fun getAppVersion(context: Context): Map<String, Any> {
        return try {
            val pm = context.packageManager
            val info = if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.TIRAMISU) {
                pm.getPackageInfo(context.packageName, PackageManager.PackageInfoFlags.of(0))
            } else {
                @Suppress("DEPRECATION")
                pm.getPackageInfo(context.packageName, 0)
            }
            val code = if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.P) {
                info.longVersionCode.toInt()
            } else {
                @Suppress("DEPRECATION")
                info.versionCode
            }
            mapOf(
                "versionName" to (info.versionName ?: "1.0.0"),
                "buildNumber" to code,
            )
        } catch (_: Exception) {
            mapOf("versionName" to "1.0.0", "buildNumber" to 1)
        }
    }

    fun getUpdateCacheDir(context: Context): String {
        val dir = context.externalCacheDir ?: context.cacheDir
        if (!dir.exists()) {
            dir.mkdirs()
        }
        return dir.absolutePath
    }

    /**
     * 拉起系统安装器安装已下载的 APK。
     * 返回值：
     * - "ok": 已拉起系统安装器
     * - "need_permission": 尚未开启“允许安装未知应用”，已跳转至系统授权页
     * - "file_missing": 安装包文件不存在
     */
    fun installApk(context: Context, filePath: String): String {
        val apkFile = File(filePath)
        if (!apkFile.exists()) {
            return "file_missing"
        }

        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O &&
            !context.packageManager.canRequestPackageInstalls()
        ) {
            val permIntent = Intent(
                Settings.ACTION_MANAGE_UNKNOWN_APP_SOURCES,
                Uri.parse("package:${context.packageName}"),
            ).apply {
                addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
            }
            context.startActivity(permIntent)
            return "need_permission"
        }

        val uri = FileProvider.getUriForFile(
            context,
            "${context.packageName}.fileprovider",
            apkFile,
        )
        val installIntent = Intent(Intent.ACTION_VIEW).apply {
            setDataAndType(uri, "application/vnd.android.package-archive")
            addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
            addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION)
        }
        context.startActivity(installIntent)
        return "ok"
    }
}
