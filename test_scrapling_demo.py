import json
from scrapling import StealthyFetcher, Fetcher
import time

def test_tieba_scrape():
    print("\n" + "="*50)
    print("正在测试百度贴吧 (Python吧) 爬取...")
    print("="*50)
    
    # 尝试使用 StealthyFetcher (浏览器模式)
    # 百度贴吧有较强的反爬虫策略，直接访问可能会遇到 403 Forbidden
    # 在实际部署中，通常需要配合代理 IP 或 Cookie 使用
    url = "https://tieba.baidu.com/f?kw=python&ie=utf-8"
    
    try:
        print(f"正在访问: {url}")
        # headless=True: 无头模式 (不显示浏览器窗口)
        # network_idle=True: 等待网络请求完成 (适用于动态页面)
        resp = StealthyFetcher.fetch(url, headless=True, network_idle=True)
        
        if resp.status == 403:
            print(f"贴吧返回 403 Forbidden。")
            print("原因: 百度识别到了自动化请求。")
            print("解决方案: 在正式代码中，我们将添加 Cookie 或使用代理池来绕过此限制。")
            return []
            
        print(f"页面标题: {resp.title}")
        
        # 贴吧帖子列表
        threads = resp.css('.j_th_tit')
        
        print(f"找到 {len(threads)} 个帖子。")
        
        results = []
        for thread in threads[:5]:
            title = thread.text.strip()
            link = thread.attrib.get('href')
            if link and not link.startswith('http'):
                link = "https://tieba.baidu.com" + link
                
            results.append({
                "platform": "tieba",
                "text": title,
                "url": link,
                "timestamp": int(time.time())
            })
            
        print("\n[提取结果示例]:")
        print(json.dumps(results, indent=2, ensure_ascii=False))
        return results

    except Exception as e:
        print(f"贴吧爬取失败: {e}")
        return []

def test_weibo_search_scrape():
    print("\n" + "="*50)
    print("正在测试微博搜索 (关键词: 网络暴力) 爬取...")
    print("="*50)
    
    # 微博移动端搜索页 (通常比PC端更开放)
    # 关键词: 网络暴力
    url = "https://m.weibo.cn/search?containerid=100103type%3D1%26q%3D%E7%BD%91%E7%BB%9C%E6%9A%B4%E5%8A%9B"
    
    try:
        print(f"正在访问: {url}")
        # 移动端页面是动态加载的，必须等待网络空闲
        resp = StealthyFetcher.fetch(url, headless=True, network_idle=True)
        
        # 移动端通常是卡片式布局 .card
        # 微博内容在 .weibo-text 或 .text-box 中 (类名可能变化，尝试通用选择器)
        # m.weibo.cn 的结构比较复杂，有时内容在 script 标签的 JSON 中
        # 这里尝试直接抓取渲染后的文本
        
        cards = resp.css('.card')
        print(f"找到 {len(cards)} 个卡片元素。")
        
        results = []
        for card in cards:
            # 尝试提取文本
            text_elems = card.css('.weibo-text') or card.css('.text') or card.css('div[class*="text"]')
            
            if not text_elems:
                continue
                
            content = text_elems[0].text.strip()
            
            # 提取昵称
            nick_elems = card.css('.m-text-cut') or card.css('.screen-name')
            author = nick_elems[0].text.strip() if nick_elems else "未知用户"
            
            # 简单的过滤：排除空内容
            if content:
                results.append({
                    "platform": "weibo",
                    "author": author,
                    "text": content[:100] + "..." if len(content) > 100 else content,
                    "timestamp": int(time.time())
                })
                
            if len(results) >= 5:  # 只取前5个
                break
        
        print("\n[提取结果示例]:")
        print(json.dumps(results, indent=2, ensure_ascii=False))
        return results

    except Exception as e:
        print(f"微博爬取失败: {e}")
        return []

if __name__ == "__main__":
    print("开始 Scrapling 爬虫测试...\n")
    test_tieba_scrape()
    test_weibo_search_scrape()
    print("\n测试结束。")
