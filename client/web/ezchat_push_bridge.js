// 极简 Safari / 浏览器 Web Push 桥接脚本（供 Flutter Web 通过 dart:js_interop 调用）
(function () {
  function urlBase64ToUint8Array(base64String) {
    const padding = '='.repeat((4 - (base64String.length % 4)) % 4);
    const base64 = (base64String + padding).replace(/-/g, '+').replace(/_/g, '/');
    const rawData = window.atob(base64);
    const outputArray = new Uint8Array(rawData.length);
    for (let i = 0; i < rawData.length; ++i) {
      outputArray[i] = rawData.charCodeAt(i);
    }
    return outputArray;
  }

  function bufferToBase64Url(buffer) {
    const bytes = new Uint8Array(buffer);
    let binary = '';
    for (let i = 0; i < bytes.byteLength; i++) {
      binary += String.fromCharCode(bytes[i]);
    }
    return window.btoa(binary).replace(/\+/g, '-').replace(/\//g, '_').replace(/=+$/, '');
  }

  function detectIos() {
    const ua = navigator.userAgent || '';
    return /iPhone|iPad|iPod/i.test(ua) || (navigator.platform === 'MacIntel' && navigator.maxTouchPoints > 1);
  }

  function detectStandalone() {
    return (
      window.matchMedia('(display-mode: standalone)').matches ||
      window.navigator.standalone === true
    );
  }

  window.ezchatGetPushStatusJson = function () {
    const supported = 'serviceWorker' in navigator && 'PushManager' in window && 'Notification' in window;
    return JSON.stringify({
      supported: supported,
      isIos: detectIos(),
      isStandalone: detectStandalone(),
      isSecureContext: Boolean(window.isSecureContext),
      permission: 'Notification' in window ? Notification.permission : 'unsupported',
    });
  };

  window.ezchatSubscribePushJson = async function (vapidPublicKey) {
    if (!('serviceWorker' in navigator) || !('PushManager' in window) || !('Notification' in window)) {
      throw new Error('当前浏览器不支持离线网页推送，请先添加到主屏幕并使用 HTTPS 打开');
    }
    const permission = await Notification.requestPermission();
    if (permission !== 'granted') {
      throw new Error('你拒绝了通知权限，请在系统设置中重新允许通知');
    }
    const reg = await navigator.serviceWorker.register('./ezchat_push_sw.js');
    await navigator.serviceWorker.ready;

    let sub = await reg.pushManager.getSubscription();
    if (!sub) {
      sub = await reg.pushManager.subscribe({
        userVisibleOnly: true,
        applicationServerKey: urlBase64ToUint8Array(vapidPublicKey),
      });
    }
    const p256dh = sub.getKey('p256dh');
    const auth = sub.getKey('auth');
    if (!p256dh || !auth) {
      throw new Error('未能获取浏览器加密推送密钥');
    }
    return JSON.stringify({
      endpoint: sub.endpoint,
      p256dh: bufferToBase64Url(p256dh),
      auth: bufferToBase64Url(auth),
    });
  };
})();
