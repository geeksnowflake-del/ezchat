"""
便捷启动入口：读取 .env 中的端口与可选 SSL 证书（绝不强制占用 443），
启动时在终端清晰打印当前监听端口与访问地址。
"""

import uvicorn

from app.core.config import get_settings


def main() -> None:
    settings = get_settings()
    use_ssl = bool(settings.ssl_certfile and settings.ssl_keyfile)
    scheme = "https" if use_ssl else "http"

    print("=" * 52)
    print(f"  {settings.app_name} 服务端正在启动...")
    print(f"  当前监听端口 : TCP {settings.app_port} ({scheme.upper()})")
    print(f"  管理员后台   : {scheme}://127.0.0.1:{settings.app_port}/admin/")
    print(f"  接口测试文档 : {scheme}://127.0.0.1:{settings.app_port}/docs")
    if use_ssl:
        print(f"  SSL 证书文件 : {settings.ssl_certfile}")
    print("=" * 52)

    uvicorn_kwargs: dict[str, object] = {
        "app": "app.main:app",
        "host": settings.app_host,
        "port": settings.app_port,
        "reload": False,
    }
    if use_ssl:
        uvicorn_kwargs["ssl_certfile"] = settings.ssl_certfile
        uvicorn_kwargs["ssl_keyfile"] = settings.ssl_keyfile

    uvicorn.run(**uvicorn_kwargs)


if __name__ == "__main__":
    main()
