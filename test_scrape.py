from scrapling import StealthyFetcher
import re

url = 'https://weibo.com'
resp = StealthyFetcher.fetch(url, headless=True, network_idle=True)

elements = resp.css('.weibo-text, .detail_wbtext_4CRf9, .wbpro-list-content, .j_d_post_content, .Post-body, article, .content, .text, p, h1, h2, h3, div.detail_wbtext_4CRf9')
if not elements:
    elements = resp.css('div[class*="text"], div[class*="content"]')

def is_valid_content(text):
    if len(text) < 5: return False
    garbage = ['modal window', '对话窗口', 'dialog window', '点赞', '转发', '评论', '收藏', '播放', '全屏', '加载中', '登录', '注册', '请输入', '密码', '下载APP', '客户端', '验证码', '找回密码', '没有帐号', '推荐', '同城', '热搜']
    for g in garbage:
        if g in text: return False
    if not re.search(r'[\u4e00-\u9fa5]', text): return False
    return True

seen = set()
results = []
for el in elements:
    text = el.text.strip()
    if is_valid_content(text) and text not in seen:
        seen.add(text)
        results.append(text)
        if len(results) >= 5: break

print(results)