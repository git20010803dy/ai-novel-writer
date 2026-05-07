"""Web API 路由"""

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel
from typing import Optional
import yaml

from novel_agent.models.factory import get_provider, list_providers
from novel_agent.config import get_provider_registry, ProviderConfig
from novel_agent.logs.logger import get_logger

router = APIRouter()


# ============ Provider 路由 ============

@router.get("/providers")
async def list_all_providers():
    """列出所有 Provider"""
    registry = get_provider_registry()
    providers = registry.list_all()
    return {
        "providers": [
            {
                "name": name,
                "enabled": config.enabled,
                "base_url": config.base_url,
                "models_count": len(config.models),
            }
            for name, config in providers.items()
        ]
    }


@router.post("/providers")
async def add_provider(config: ProviderConfig):
    """添加 Provider"""
    registry = get_provider_registry()
    registry.add(config)
    return {"success": True, "name": config.name}


@router.delete("/providers/{name}")
async def remove_provider(name: str):
    """删除 Provider"""
    registry = get_provider_registry()
    if registry.remove(name):
        return {"success": True}
    raise HTTPException(status_code=404, detail="Provider not found")


@router.post("/providers/test")
async def test_provider(config: ProviderConfig):
    """测试 Provider 连接"""
    provider = get_provider(
        config.name,
        api_key=config.api_key,
        base_url=config.base_url,
    )
    if not provider:
        raise HTTPException(status_code=400, detail="Cannot create provider")
    
    success, message = provider.test_connection()
    return {"success": success, "message": message}


# ============ 项目路由 ============

@router.get("/projects")
async def list_projects():
    """列出所有项目"""
    projects_dir = get_projects_dir()
    if not projects_dir.exists():
        return {"projects": []}
    
    projects = []
    for d in projects_dir.iterdir():
        if d.is_dir():
            config_file = d / "config.yaml"
            if config_file.exists():
                projects.append({
                    "name": d.name,
                    "path": str(d),
                })
    
    return {"projects": projects}


def get_projects_dir():
    """获取项目目录"""
    from pathlib import Path
    return Path("/mnt/e/works_wsl2_hermes/novel-projects")


# ============ 角色路由 ============

class CharacterCreate(BaseModel):
    name: str
    role: str = "主角"
    project: str


@router.post("/characters")
async def create_character(data: CharacterCreate):
    """创建角色"""
    from pathlib import Path
    import yaml
    
    projects_dir = get_projects_dir()
    project_dir = projects_dir / data.project
    if not project_dir.exists():
        raise HTTPException(status_code=404, detail="Project not found")
    
    characters_dir = project_dir / "characters"
    characters_dir.mkdir(exist_ok=True)
    
    char_file = characters_dir / f"{data.name}.yaml"
    if char_file.exists():
        raise HTTPException(status_code=400, detail="Character already exists")
    
    char_data = {
        "name": data.name,
        "role": data.role,
        "base": {
            "age": "?",
            "gender": "?",
            "appearance": "待补充",
            "personality": "待补充",
            "background": "待补充",
        },
        "speech": {
            "style": "待定",
            "vocabulary": "待定",
            "sentence_patterns": "待定",
            "dialogue_examples": [],
        },
        "relationships": [],
        "state": {
            "location": "待定",
            "mood": "待定",
            "goal": "待定",
            "recent_events": [],
        },
        "core_traits": [],
        "abilities": [],
    }
    
    with open(char_file, "w", encoding="utf-8") as f:
        yaml.dump(char_data, f, allow_unicode=True, default_flow_style=False)
    
    return {"success": True, "path": str(char_file)}


@router.get("/projects/{project}/characters")
async def list_characters(project: str):
    """列出项目中的角色"""
    from pathlib import Path
    import yaml
    
    projects_dir = get_projects_dir()
    project_dir = projects_dir / project
    characters_dir = project_dir / "characters"
    
    if not characters_dir.exists():
        return {"characters": []}
    
    characters = []
    for char_file in characters_dir.glob("*.yaml"):
        with open(char_file, "r", encoding="utf-8") as f:
            data = yaml.safe_load(f)
            characters.append({
                "name": data.get("name", char_file.stem),
                "role": data.get("role", "?"),
                "file": str(char_file),
            })
    
    return {"characters": characters}


# ============ 日志路由 ============

@router.get("/logs/stats")
async def get_logs_stats(from_date: Optional[str] = None, to_date: Optional[str] = None):
    """获取 Token 消耗统计"""
    logger = get_logger()
    stats = logger.stats(from_date=from_date, to_date=to_date)
    return stats


@router.get("/logs/recent")
async def get_recent_logs(limit: int = 10, provider: Optional[str] = None):
    """获取最近的调用日志"""
    logger = get_logger()
    logs = logger.query(provider=provider, limit=limit)
    
    return {
        "logs": [
            {
                "id": log.id,
                "timestamp": log.timestamp,
                "provider": log.provider,
                "model": log.model,
                "tokens": log.tokens,
                "latency_ms": log.latency_ms,
                "status": log.status,
            }
            for log in logs
        ]
    }
