"""M0 验收测试：ID 稳定性、时间解析、假作者清理、字段完整率。

不依赖 pytest，直接运行：
    python tests/test_normalizer.py
"""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import normalizer as N


def test_post_id_stable():
    a = N.make_post_id("tieba", "643630965")
    b = N.make_post_id("tieba", "643630965")
    c = N.make_post_id("weibo", "643630965")
    assert a == b, "同一内容两次计算结果必须一致"
    assert a != c, "跨平台同 ID 不能撞车"
    assert len(a) == 16
    print("  OK  post_id 稳定且跨平台不撞")


def test_time_parsing():
    cases = [
        (1700000000, 1700000000),
        (1700000000000, 1700000000),
        ("1700000000", 1700000000),
        ("2026-12-08T10:00:00Z", 1796724000),
        ("2026-12-08 10:00:00", 1796724000),
        ("", 0),
        (None, 0),
    ]
    for raw, want in cases:
        got, src = N.normalize_time(raw)
        assert got == want, f"时间解析错误: {raw!r} -> {got}, 期望 {want}"
        assert src == ("native" if want else "missing")
    print("  OK  时间解析（秒/毫秒/ISO/空值）")


def test_fake_author_cleared():
    r = N.normalize({"id": "123", "platform": "tieba", "text": "x", "author_id": "tieba_user"})
    assert r["author_uid"] == "", "假作者常量必须清空"
    assert r["author_resolved"] is False
    print("  OK  假作者 tieba_user 被清空")


def test_text_fallback_flagged():
    r = N.normalize({"platform": "weibo", "text": "没有原生 ID 的内容", "author_uid": ""})
    assert r["is_stable_id"] is False
    assert r["post_id"], "兜底也要有 ID，便于入库"
    r2 = N.normalize({"platform": "weibo", "text": "没有原生 ID 的内容"})
    assert r["post_id"] == r2["post_id"], "同样正文兜底 ID 应可复现"
    print("  OK  无原生 ID 时兜底可复现且被标记")


def test_native_id_preferred():
    r = N.normalize({"native_id": "643630965", "platform": "tieba", "text": "x"})
    assert r["is_stable_id"] is True
    assert r["post_id"] == N.make_post_id("tieba", "643630965")
    print("  OK  有原生 ID 时优先使用")


def test_defaults_and_media():
    r = N.normalize({
        "native_id": "1", "platform": "weibo", "text": "x",
        "image_urls": ["a.jpg", "b.jpg"],
    })
    assert r["parent_id"] is None
    assert r["interactions"] == {}
    assert r["media_count"] == 2
    assert r["time_source"] == "missing" and r["created_at"] == 0
    print("  OK  默认字段与图片计数")


def test_quality_report():
    rows = [
        N.normalize({"native_id": "1", "platform": "a", "text": "x", "author_uid": "u1", "created_at": 1700000000}),
        N.normalize({"native_id": "2", "platform": "a", "text": "y", "author_id": "tieba_user"}),
    ]
    q = N.quality_report(rows)
    assert q["total"] == 2
    assert q["author_resolved"] == 0.5
    assert q["time_native"] == 0.5
    assert q["post_id_unique"] == 1.0
    print("  OK  quality_report 统计正确", q)


if __name__ == "__main__":
    print("M0 / normalizer 测试")
    for fn in [
        test_post_id_stable,
        test_time_parsing,
        test_fake_author_cleared,
        test_text_fallback_flagged,
        test_native_id_preferred,
        test_defaults_and_media,
        test_quality_report,
    ]:
        fn()
    print("全部通过")
