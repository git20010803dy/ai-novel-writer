"""日志模块 - 记录每次 LLM 调用"""

import json
import uuid
from datetime import datetime
from pathlib import Path
from dataclasses import dataclass, field, asdict
from typing import Optional
from novel_agent.models.provider import ChatResponse, TokenUsage


@dataclass
class CallLog:
    """LLM 调用日志"""
    id: str
    timestamp: str
    provider: str
    model: str
    
    # 原始输入
    request: dict
    
    # 原始输出
    response: Optional[dict] = None
    
    # Token 消耗
    tokens: Optional[dict] = None
    
    # 延迟
    latency_ms: int = 0
    
    # 状态
    status: str = "success"  # success, error
    error: Optional[str] = None
    
    @classmethod
    def from_response(
        cls,
        provider: str,
        model: str,
        request: dict,
        response: ChatResponse,
        latency_ms: int,
    ) -> "CallLog":
        """从 ChatResponse 创建日志"""
        return cls(
            id=f"call_{datetime.now().strftime('%Y%m%d_%H%M%S')}_{uuid.uuid4().hex[:6]}",
            timestamp=datetime.now().isoformat(),
            provider=provider,
            model=model,
            request=request,
            response=response.raw_response,
            tokens=asdict(response.usage) if response.usage else None,
            latency_ms=latency_ms,
            status="error" if response.error else "success",
            error=response.error,
        )
    
    def to_dict(self) -> dict:
        """转换为字典"""
        return asdict(self)
    
    def to_json(self) -> str:
        """转换为 JSON 字符串（紧凑格式，每行一个对象）"""
        return json.dumps(self.to_dict(), ensure_ascii=False, separators=(",", ":"))


class CallLogger:
    """调用日志记录器"""
    
    def __init__(self, log_dir: Optional[Path] = None):
        """
        初始化日志记录器
        
        Args:
            log_dir: 日志目录，默认为 ~/.novel-agent/logs
        """
        if log_dir is None:
            log_dir = Path.home() / ".novel-agent" / "logs" / "calls"
        
        self.log_dir = Path(log_dir)
        self.log_dir.mkdir(parents=True, exist_ok=True)
        
        # 按天分组的日志文件
        self._today_file: Optional[Path] = None
        self._update_daily_file()
    
    def _update_daily_file(self):
        """更新当日日志文件"""
        today = datetime.now().strftime("%Y-%m-%d")
        self._today_file = self.log_dir / f"calls_{today}.jsonl"
    
    def log(self, call_log: CallLog):
        """
        记录一次调用
        
        Args:
            call_log: 调用日志
        """
        # 检查是否需要切换文件
        current_date = datetime.now().strftime("%Y-%m-%d")
        if self._today_file and self._today_file.stem != f"calls_{current_date}":
            self._update_daily_file()
        
        # 写入 JSONL 文件
        with open(self._today_file, "a", encoding="utf-8") as f:
            f.write(call_log.to_json() + "\n")
    
    def query(
        self,
        provider: Optional[str] = None,
        model: Optional[str] = None,
        status: Optional[str] = None,
        from_date: Optional[str] = None,
        to_date: Optional[str] = None,
        limit: int = 100,
    ) -> list[CallLog]:
        """
        查询日志
        
        Args:
            provider: 按 Provider 筛选
            model: 按 Model 筛选
            status: 按状态筛选
            from_date: 开始日期 (YYYY-MM-DD)
            to_date: 结束日期 (YYYY-MM-DD)
            limit: 返回数量
            
        Returns:
            日志列表
        """
        logs = []
        
        # 确定搜索的日期范围
        if from_date and to_date:
            date_range = self._date_range(from_date, to_date)
        elif from_date:
            date_range = self._date_range(from_date, datetime.now().strftime("%Y-%m-%d"))
        else:
            date_range = [datetime.now().strftime("%Y-%m-%d")]
        
        for date_str in date_range:
            log_file = self.log_dir / f"calls_{date_str}.jsonl"
            if not log_file.exists():
                continue
            
            with open(log_file, "r", encoding="utf-8") as f:
                for line in f:
                    if not line.strip():
                        continue
                    try:
                        data = json.loads(line)
                        call_log = CallLog(**data)
                        
                        # 应用筛选条件
                        if provider and call_log.provider != provider:
                            continue
                        if model and call_log.model != model:
                            continue
                        if status and call_log.status != status:
                            continue
                        
                        logs.append(call_log)
                        
                        if len(logs) >= limit:
                            break
                    except Exception:
                        continue
        
        # 按时间倒序
        logs.sort(key=lambda x: x.timestamp, reverse=True)
        return logs[:limit]
    
    def _date_range(self, from_date: str, to_date: str) -> list[str]:
        """生成日期范围"""
        from datetime import datetime, timedelta
        
        start = datetime.strptime(from_date, "%Y-%m-%d")
        end = datetime.strptime(to_date, "%Y-%m-%d")
        
        dates = []
        current = start
        while current <= end:
            dates.append(current.strftime("%Y-%m-%d"))
            current += timedelta(days=1)
        
        return dates
    
    def stats(
        self,
        from_date: Optional[str] = None,
        to_date: Optional[str] = None,
    ) -> dict:
        """
        统计 Token 消耗
        
        Returns:
            统计数据字典
        """
        logs = self.query(from_date=from_date, to_date=to_date, limit=10000)
        
        total_calls = len(logs)
        total_prompt = 0
        total_completion = 0
        total_tokens = 0
        
        by_provider = {}
        by_model = {}
        
        for log in logs:
            if log.tokens:
                prompt = log.tokens.get("prompt_tokens", 0)
                completion = log.tokens.get("completion_tokens", 0)
                total = log.tokens.get("total_tokens", 0)
                
                total_prompt += prompt
                total_completion += completion
                total_tokens += total
                
                # 按 Provider 统计
                if log.provider not in by_provider:
                    by_provider[log.provider] = {"prompt": 0, "completion": 0, "total": 0, "calls": 0}
                by_provider[log.provider]["prompt"] += prompt
                by_provider[log.provider]["completion"] += completion
                by_provider[log.provider]["total"] += total
                by_provider[log.provider]["calls"] += 1
                
                # 按 Model 统计
                if log.model not in by_model:
                    by_model[log.model] = {"prompt": 0, "completion": 0, "total": 0, "calls": 0}
                by_model[log.model]["prompt"] += prompt
                by_model[log.model]["completion"] += completion
                by_model[log.model]["total"] += total
                by_model[log.model]["calls"] += 1
        
        return {
            "total_calls": total_calls,
            "total_prompt_tokens": total_prompt,
            "total_completion_tokens": total_completion,
            "total_tokens": total_tokens,
            "by_provider": by_provider,
            "by_model": by_model,
            "from_date": from_date,
            "to_date": to_date,
        }


# 全局日志记录器实例
_logger: Optional[CallLogger] = None


def get_logger() -> CallLogger:
    """获取全局日志记录器"""
    global _logger
    if _logger is None:
        _logger = CallLogger()
    return _logger
