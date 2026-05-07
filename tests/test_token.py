"""测试 Token 估算"""

import pytest
from novel_agent.utils.token import estimate_tokens, count_chars, truncate_text


class TestEstimateTokens:
    def test_empty_text(self):
        assert estimate_tokens("") == 0
        assert estimate_tokens(None) == 0
    
    def test_english_text(self):
        # 英文约 4 字符/token
        text = "Hello, world!"
        assert estimate_tokens(text) == len(text) // 4
    
    def test_chinese_text(self):
        # 中文约 2 字符/token
        text = "你好世界"  # 去掉中文标点避免干扰
        result = estimate_tokens(text)
        assert result >= 2  # 至少 2 tokens
    
    def test_mixed_text(self):
        text = "Hello 你好"
        # "Hello " = 6 chars / 4 ≈ 1.5
        # "你好" = 2 chars / 2 = 1
        result = estimate_tokens(text)
        assert result >= 2


class TestCountChars:
    def test_count_chinese(self):
        result = count_chars("你好")
        assert result["chinese"] == 2
        assert result["total"] == 2
    
    def test_count_english(self):
        result = count_chars("Hello")
        assert result["english"] == 5
        assert result["total"] == 5
    
    def test_count_mixed(self):
        result = count_chars("Hello你好")
        assert result["chinese"] == 2
        assert result["english"] == 5
        assert result["total"] == 7


class TestTruncateText:
    def test_no_truncate_needed(self):
        text = "短文本"
        result = truncate_text(text, max_tokens=100)
        assert result == text
    
    def test_truncate_long_text(self):
        text = "这" * 100  # 100 个中文字符
        result = truncate_text(text, max_tokens=20)
        assert estimate_tokens(result) <= 20
        assert result.endswith("...")
