"""Token 估算工具"""

import re


def estimate_tokens(text: str) -> int:
    """
    估算 token 数量
    
    简单估算方法:
    - 中文约 2 字符/token
    - 英文约 4 字符/token
    
    Args:
        text: 要估算的文本
        
    Returns:
        估算的 token 数量
    """
    if not text:
        return 0
    
    # 计算中文字符
    chinese_chars = len(re.findall(r'[\u4e00-\u9fff]', text))
    
    # 计算其他字符
    other_chars = len(text) - chinese_chars
    
    # 估算
    return chinese_chars // 2 + other_chars // 4


def count_chars(text: str) -> dict:
    """
    统计字符数
    
    Args:
        text: 要统计的文本
        
    Returns:
        字符统计字典
    """
    if not text:
        return {
            "total": 0,
            "chinese": 0,
            "english": 0,
            "space": 0,
            "other": 0,
        }
    
    chinese = len(re.findall(r'[\u4e00-\u9fff]', text))
    english = len(re.findall(r'[a-zA-Z]', text))
    space = len(re.findall(r'\s', text))
    other = len(text) - chinese - english - space
    
    return {
        "total": len(text),
        "chinese": chinese,
        "english": english,
        "space": space,
        "other": other,
    }


def truncate_text(text: str, max_tokens: int, suffix: str = "...") -> str:
    """
    按 token 数量截断文本
    
    Args:
        text: 要截断的文本
        max_tokens: 最大 token 数
        suffix: 截断后缀
        
    Returns:
        截断后的文本
    """
    if estimate_tokens(text) <= max_tokens:
        return text
    
    # 二分查找合适的截断点
    left, right = 0, len(text)
    
    while left < right:
        mid = (left + right + 1) // 2
        
        if estimate_tokens(text[:mid]) <= max_tokens:
            left = mid
        else:
            right = mid - 1
    
    return text[:left] + suffix
