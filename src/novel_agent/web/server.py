"""Web 服务器"""

from fastapi import FastAPI, HTTPException
from fastapi.staticfiles import StaticFiles
from fastapi.responses import HTMLResponse, JSONResponse
from fastapi.middleware.cors import CORSMiddleware
from pathlib import Path
import uvicorn

from novel_agent.web.routes import router


def create_app(static_dir: Path = None) -> FastAPI:
    """
    创建 FastAPI 应用
    
    Args:
        static_dir: 静态文件目录
        
    Returns:
        FastAPI 应用实例
    """
    app = FastAPI(
        title="Novel Agent",
        description="智能小说创作助手 - Web UI",
        version="0.1.0",
    )
    
    # CORS
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    
    # 注册路由
    app.include_router(router, prefix="/api")
    
    # 挂载静态文件
    if static_dir and static_dir.exists():
        app.mount("/static", StaticFiles(directory=str(static_dir)), name="static")
    
    @app.get("/", response_class=HTMLResponse)
    async def root():
        """返回 HTML 页面"""
        html_path = static_dir / "index.html" if static_dir else None
        if html_path and html_path.exists():
            return html_path.read_text(encoding="utf-8")
        return """
        <!DOCTYPE html>
        <html>
        <head>
            <title>Novel Agent</title>
            <meta charset="utf-8">
            <style>
                body { font-family: system-ui; max-width: 800px; margin: 50px auto; padding: 20px; }
                h1 { color: #333; }
                .info { background: #f5f5f5; padding: 20px; border-radius: 8px; }
                code { background: #eee; padding: 2px 6px; border-radius: 3px; }
            </style>
        </head>
        <body>
            <h1>🤖 Novel Agent</h1>
            <div class="info">
                <p><strong>智能小说创作助手</strong></p>
                <p>Web UI 正在运行中...</p>
                <p>API 端点: <code>/api</code></p>
            </div>
        </body>
        </html>
        """
    
    return app


def run_server(
    host: str = "0.0.0.0",
    port: int = 8765,
    static_dir: Path = None,
    reload: bool = False,
):
    """
    运行 Web 服务器
    
    Args:
        host: 主机地址
        port: 端口
        static_dir: 静态文件目录
        reload: 是否热重载
    """
    app = create_app(static_dir)
    
    uvicorn.run(
        app,
        host=host,
        port=port,
        reload=reload,
    )
