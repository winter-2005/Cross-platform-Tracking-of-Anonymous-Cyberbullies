import utils_crawler as uc
import time
import re
import requests
import json
import normalizer
from scrapling import StealthyFetcher, Fetcher

def _tid_from_link(link):
    """从 /p/<tid> 里取贴吧帖子原生 ID。"""
    m = re.search(r"/p/(\d+)", link or "")
    return m.group(1) if m else ""

def fetch_weibo_scrapling(keyword="网络暴力", limit=20):
    """
    使用 Scrapling 抓取微博移动端搜索结果
    """
    print(f"正在使用 Scrapling 抓取微博，关键词: {keyword}...")
    data = []
    
    # 微博移动端搜索 URL
    url = f"https://m.weibo.cn/search?containerid=100103type%3D1%26q%3D{keyword}"
    
    try:
        # 使用 StealthyFetcher 获取动态页面
        resp = StealthyFetcher.fetch(url, headless=True, network_idle=True)
        
        # 微博移动端卡片
        cards = resp.css('.card')
        print(f"[Debug] 找到 {len(cards)} 个微博卡片")
        
        for card in cards:
            if len(data) >= limit: break
            
            # 提取微博正文
            text_elems = card.css('.weibo-text') or card.css('.text') or card.css('div[class*="text"]')
            if not text_elems: continue
            
            content = text_elems[0].text.strip()
            if not content: continue
            
            # 提取作者昵称（不是 uid，只做展示）
            nick_elems = card.css('.m-text-cut') or card.css('.screen-name')
            author = nick_elems[0].text.strip() if nick_elems else ""

            # 原生 ID：优先从 /detail/<mid> 链接取；取不到就留空，由 normalizer 标记不稳定
            mid = ""
            for a in card.css('a[href*="/detail/"]'):
                m = re.search(r"/detail/(\d+)", a.attrib.get("href", ""))
                if m:
                    mid = m.group(1)
                    break

            data.append({
                "native_id": mid,
                "parent_id": None,
                "text": content,
                "author_uid": "",          # 列表页拿不到数字 uid，不编造
                "author_name": author,
                "platform": "weibo",
                "created_at": "",          # 列表页无可靠时间，留空
                "interactions": {},
                "type": "post"
            })
            
    except Exception as e:
        print(f"微博 Scrapling 抓取失败: {e}")
        
    return normalizer.normalize_all(data)

def fetch_tieba_scrapling(kw="python", limit=20, cookie_str=None):
    """
    使用 Scrapling 抓取百度贴吧，支持 Cookie 认证
    """
    print(f"正在使用 Scrapling 抓取贴吧: {kw}...")
    data = []
    
    url = f"https://tieba.baidu.com/f?kw={kw}&ie=utf-8"
    
    # 解析 Cookie 字符串
    cookies = {}
    if cookie_str:
        cookies = uc.parse_cookies_str(cookie_str)
    
    try:
        # 使用 StealthyFetcher，带上 Cookie
        # 百度贴吧对无头浏览器检测极严，有时需要设置特殊的 User-Agent
        
        headers = {
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
            "Referer": "https://www.baidu.com/"
        }
        
        # 构造 Context Arguments
        context_args = {
            "user_agent": headers["User-Agent"]
        }
        
        if cookies:
            p_cookies = []
            for k, v in cookies.items():
                p_cookies.append({
                    "name": k, 
                    "value": v, 
                    "domain": ".baidu.com", 
                    "path": "/"
                })
            context_args["cookies"] = p_cookies
            
        # 百度贴吧在某些环境下需要关闭无头模式或使用特定的指纹
        # 尝试增加网络空闲等待时间
        resp = StealthyFetcher.fetch(url, headless=True, network_idle=True, context_creation_args=context_args)
        
        if resp.status == 403:
            print("[Warn] 贴吧 PC 版返回 403，尝试抓取移动版 (wapp.baidu.com)...")
            # 移动版 URL
            url_mobile = f"https://tieba.baidu.com/mo/q/m?kw={kw}"
            # 移动版不需要 PC Cookie，尝试匿名访问
            resp = StealthyFetcher.fetch(url_mobile, headless=True, network_idle=True)
            
            if resp.status == 200:
                print("[Info] 移动版访问成功！")
                
                # 简化处理：直接查找所有帖子链接
                threads = resp.css('li.list-item') or resp.css('.tl_shadow')
                
                print(f"[Debug] 移动版找到 {len(threads)} 个帖子")
                
                for thread in threads:
                    if len(data) >= limit: break
                    
                    # 调试：打印第一个帖子的内容以便分析
                    # if len(data) == 0:
                    #     print(f"[Debug] First thread HTML: {thread.html}")
                    
                    # 提取标题
                    try:
                        # 尝试查找 .ti_title 或 .thread-title
                        title_elem = thread.css('.ti_title') or \
                                     thread.css('.thread-title') or \
                                     thread.css('.title')
                        if not title_elem:
                             # 尝试直接从文本提取 (如果是纯文本列表)
                             # 有些版本直接在 a 标签里
                             if thread.tag == 'a':
                                 title = thread.text.strip()
                             else:
                                 # 尝试找内部的第一个 a 标签
                                 a_tag = thread.css('a')
                                 if a_tag:
                                     title = a_tag[0].text.strip()
                                 else:
                                     continue
                        else:
                            title = title_elem[0].text.strip()
                    except:
                        continue
                        
                    if not title: continue
                    
                    # 提取链接
                    # wapp 版通常链接在 data-tid 或子元素 a 的 href
                    link = thread.attrib.get('data-tid') or thread.attrib.get('href')
                    if not link:
                        a_tag = thread.css('a')
                        if a_tag:
                            link = a_tag[0].attrib.get('href')
                            if link and not link.startswith('http'):
                                 link = f"https://tieba.baidu.com{link}"
                    
                    # 过滤无效数据 (如“广告”、“推荐”)
                    if "广告" in title or len(title) < 2:
                        continue

                    t_id = _tid_from_link(link)
                    
                    data.append({
                        "native_id": t_id,
                        "parent_id": None,
                        "text": title,
                        "author_uid": "",
                        "platform": "tieba",
                        "created_at": "",
                        "interactions": {},
                        "type": "post"
                    })
                return normalizer.normalize_all(data)
        
        if resp.status == 403:
             print("[Warn] 贴吧浏览器模式返回 403，尝试纯 HTTP 请求模式...")
             # 最后的尝试：使用 Fetcher (基于 httpx) 发送 Cookie
             # 有时浏览器指纹会被检测，而带 Cookie 的简单请求反而能过（或者 Cookie 必须配合非浏览器环境）
             
             # Fetcher 需要 auto_match=False
             # 0.4.2 版本 Fetcher 初始化不接受 auto_match，需使用 configure
             fetcher = Fetcher()
             # configure 可能是类方法或实例方法，根据错误提示 Use `Fetcher.configure()`
             # 尝试不传参，或者查阅源码，这里暂时注释掉 configure 调用，依赖默认行为
             # fetcher.configure(auto_match=False) 
             
             # 构造 headers
             http_headers = headers.copy()
             if cookies:
                 cookie_str = "; ".join([f"{k}={v}" for k, v in cookies.items()])
                 http_headers["Cookie"] = cookie_str
                 
             # Scrapling Fetcher 实例化后调用 get 方法 (根据 0.4.2 版本文档)
             # get 返回的是 Response 对象
             # resp = fetcher.get(url, headers=http_headers)
             
             # 如果 Scrapling 的 Fetcher 还是不行，降级到 requests
             import requests
             try:
                 print("[Info] 尝试降级使用 requests 抓取贴吧...")
                 
                 # 使用 requests 时，header 不要带过于复杂的指纹，有时简单的更好
                 req_headers = {
                     "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
                     "Referer": "https://www.baidu.com/"
                 }
                 if cookies:
                     cookie_str = "; ".join([f"{k}={v}" for k, v in cookies.items()])
                     req_headers["Cookie"] = cookie_str
                 
                 # 增加超时时间，贴吧响应较慢
                 r = requests.get(url, headers=req_headers, timeout=20)
                 
                 if r.status_code == 200:
                     # 打印部分源码以供调试
                     # print(f"[Debug] requests source: {r.text[:1000]}")
                     
                     # 将 requests 的响应包装成类似 Scrapling 的对象
                     from scrapling import Response
                     resp = Response(url=url, text=r.text, body=r.content, status=r.status_code)
                 else:
                     print(f"[Warn] requests 返回状态码: {r.status_code}")
                     return []
             except Exception as req_err:
                 print(f"[Error] requests 请求失败: {req_err}")
                 return []
             
             if resp.status == 200:
                 print("[Info] HTTP 模式访问成功！")
                 
                 # 调试：打印部分响应内容以检查结构
                 # print(f"[Debug] Response Text Preview: {resp.text[:500]}")
                 
                 # 尝试多种选择器
                 # 百度贴吧 PC 端的 HTML 结构比较复杂，帖子列表有时在 script 标签中（BigPipe）
                 # 但通常会有 .j_th_tit 类名
                 threads = resp.css('.j_th_tit') or \
                           resp.css('.threadlist_title') or \
                           resp.css('a.j_th_tit') or \
                           resp.css('.t_con a.j_th_tit')
                 
                 # 如果 CSS 选择器失效，尝试 XPath
                 if not threads:
                     # 尝试更宽泛的 XPath
                     threads = resp.xpath('//a[contains(@class, "j_th_tit")]')
                     
                 # 依然找不到？可能是 BigPipe 动态加载
                 # 尝试在 HTML 源码中搜索帖子数据
                 if not threads:
                     print("[Warn] CSS/XPath 均未找到帖子，尝试正则提取...")
                     # 打印部分源码以供调试 (如果还是失败，可以开启此行查看返回了什么)
                     # print(f"[Debug] Source: {resp.text[:2000]}")
                      
                     import re
                     # 提取帖子链接和标题的正则 (放宽匹配规则)
                     # 尝试匹配 title="xxx" 和 href="/p/xxx"
                     # 注意: 百度贴吧的 title 属性有时不在 a 标签，而是在 data-field 中
                      
                     # 规则1: 匹配标准 PC 版链接
                     pattern1 = re.compile(r'href="(/p/\d+)"[^>]*title="([^"]+)"', re.IGNORECASE)
                     matches = pattern1.findall(resp.text)
                      
                     # 规则2: 匹配 data-field 中的数据 (常见于 BigPipe)
                     # data-field='{"id":123,"author_name":"xxx","title":"xxx"...}'
                     # 这种通常需要解析 JSON，这里简化尝试正则提取 title
                     if not matches:
                          pattern2 = re.compile(r'"title":"([^"]+)","url":"(/p/\d+)"', re.IGNORECASE)
                          matches_json = pattern2.findall(resp.text)
                          # 调整顺序以匹配 (link, title)
                          matches = [(m[1], m[0]) for m in matches_json]

                     if matches:
                         print(f"[Debug] 正则找到 {len(matches)} 个帖子")
                         # 去重
                         seen = set()
                         for link_path, title in matches:
                             if len(data) >= limit: break
                             if link_path in seen: continue
                             seen.add(link_path)
                              
                             # 解码 unicode escape (针对 JSON 数据)
                             try:
                                 title = title.encode('utf-8').decode('unicode_escape')
                             except:
                                 pass
                              
                             link = f"https://tieba.baidu.com{link_path}"
                             t_id = link_path.split('/')[-1]
                              
                             data.append({
                                "native_id": t_id,
                                "parent_id": None,
                                "text": title,
                                "author_uid": "",
                                "platform": "tieba",
                                "created_at": "",
                                "interactions": {},
                                "type": "post"
                             })
                         return normalizer.normalize_all(data)
                 
                 print(f"[Debug] HTTP 模式找到 {len(threads)} 个帖子")
                 
                 for thread in threads:
                     if len(data) >= limit: break
                     title = thread.text.strip()
                     link = thread.attrib.get('href')
                     if link and not link.startswith('http'):
                         link = "https://tieba.baidu.com" + link
                     t_id = _tid_from_link(link)
                     
                     data.append({
                        "native_id": t_id,
                        "parent_id": None,
                        "text": title,
                        "author_uid": "",
                        "platform": "tieba",
                        "created_at": "",
                        "interactions": {},
                        "type": "post"
                     })
                 return normalizer.normalize_all(data)

             print("[Error] 贴吧所有尝试均返回 403，Cookie 可能失效或 IP 被封")
             return []
            
        # 贴吧列表
        threads = resp.css('.j_th_tit')
        print(f"[Debug] 找到 {len(threads)} 个贴吧帖子")
        
        for thread in threads:
            if len(data) >= limit: break
            
            title = thread.text.strip()
            link = thread.attrib.get('href')
            
            if not title: continue
            
            t_id = _tid_from_link(link)
            
            if link and not link.startswith('http'):
                link = "https://tieba.baidu.com" + link
            
            # 尝试进入帖子抓取一楼内容（可选，视速度而定）
            # 为保证速度，暂时只抓标题
            
            data.append({
                "native_id": t_id,
                "parent_id": None,
                "text": title,
                "author_uid": "",  # 列表页拿不到 uid，不编造
                "platform": "tieba",
                "created_at": "",
                "interactions": {},
                "type": "post"
            })
            
    except Exception as e:
        print(f"贴吧 Scrapling 抓取失败: {e}")
        
    return normalizer.normalize_all(data)

def fetch_v2ex_real(limit=20):
    """
    抓取 V2EX 热门话题 (Hot Topics)
    官方 API: https://www.v2ex.com/api/topics/hot.json
    """
    data = []
    print("正在抓取 V2EX 热门话题...")
    
    try:
        url = "https://www.v2ex.com/api/topics/hot.json"
        resp = uc.fetch_with_retry(url)
        if not resp:
            print("[Warn] V2EX API 请求失败")
            return []
            
        topics = resp.json()
        print(f"[Debug] V2EX API 返回了 {len(topics)} 个话题")
        
        for topic in topics:
            if len(data) >= limit: break
            
            t_id = topic.get("id")
            title = topic.get("title", "")
            content = topic.get("content", "")
            
            # 清洗内容 (V2EX 可能包含 Markdown)
            if content:
                full_text = f"{title}\n{content}"
            else:
                full_text = title
                
            _v2_user = topic.get("member", {}).get("username", "") or ""
            data.append({
                "native_id": str(t_id),
                "parent_id": None,
                "text": full_text,
                "author_uid": _v2_user,        # V2EX 用户名即稳定标识
                "author_name": _v2_user,
                "platform": "v2ex",
                "created_at": topic.get("created", 0),
                "interactions": {"replies": topic.get("replies", 0)},
                "type": "topic"
            })
            
            # V2EX 的回复需要单独抓取 (每页 API 请求)，为避免过于频繁，
            # 这里仅抓取回复数 > 0 的前几个话题的回复
            if topic.get("replies", 0) > 0 and len(data) < limit:
                # print(f"  -> 抓取 V2EX 话题 {t_id} 的回复...")
                replies_url = f"https://www.v2ex.com/api/replies/show.json?topic_id={t_id}"
                r_resp = uc.fetch_with_retry(replies_url)
                if r_resp:
                    replies = r_resp.json()
                    for rep in replies[:3]: # 只取前3条回复
                        if len(data) >= limit: break
                        
                        r_content = rep.get("content", "")
                        if not r_content: continue
                        
                        _v2_rep = rep.get("member", {}).get("username", "") or ""
                        data.append({
                            "native_id": str(rep.get("id")),
                            "parent_id": str(t_id),
                            "text": f"[回复] {r_content[:500]}",
                            "author_uid": _v2_rep,
                            "author_name": _v2_rep,
                            "platform": "v2ex",
                            "created_at": rep.get("created", 0),
                            "interactions": {},
                            "type": "reply"
                        })
                        
    except Exception as e:
        print(f"V2EX 抓取失败: {e}")
        
    return normalizer.normalize_all(data)

def fetch_reddit_public(subreddit="all", limit=25):
    """
    抓取 Reddit 公开数据
    使用 Scrapling 的 StealthyFetcher 以绕过 429/403 限制
    """
    import random
    
    print(f"正在抓取 r/{subreddit} 的最新帖子列表...")
    data = []
    
    # Reddit JSON API URL
    url = f"https://www.reddit.com/r/{subreddit}/new.json?limit={min(limit, 50)}"
    
    # 优先尝试 requests，因为 Scrapling 默认的 headless 模式可能被 Reddit 强指纹检测识别为 Bot
    # 而简单的 requests 有时配合合理的 User-Agent 反而能过
    import requests
    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
    }
    
    try:
        r = requests.get(url, headers=headers, timeout=10)
        if r.status_code == 200:
            try:
                j = r.json()
                items = j.get("data", {}).get("children", [])
                
                # ... processing logic ...
                for it in items:
                    if len(data) >= limit: break
                        
                    d = it.get("data", {})
                    post_id = d.get("id")
                    title = d.get("title", "")
                    selftext = d.get("selftext", "")
                    
                    full_text = title
                    if selftext:
                        full_text = f"{title}\n{selftext}"
                    
                    data.append({
                        "native_id": d.get("name") or post_id,
                        "parent_id": None,
                        "text": full_text,
                        "author_uid": d.get("author_fullname") or d.get("author") or "",
                        "author_name": d.get("author") or "",
                        "platform": "reddit",
                        "created_at": d.get("created_utc", 0),
                        "interactions": {"upvotes": d.get("ups", 0), "replies": d.get("num_comments", 0)},
                        "type": "post"
                    })
                return normalizer.normalize_all(data)
            except Exception as e:
                print(f"[Warn] requests JSON 解析失败: {e}")
    except Exception as e:
        print(f"[Warn] requests 尝试失败: {e}")
        
    # 如果 requests 失败，尝试 Scrapling (作为备选，或者用于处理非 JSON 页面)
    try:
        extra_headers = {
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,*/*;q=0.8",
            "Accept-Language": "en-US,en;q=0.5",
        }
        
        # 尝试使用 stealthy 模式，但不做过多指纹修改，有时默认的更好
        resp = StealthyFetcher.fetch(url, headless=True, network_idle=True)
        
        if resp.status in [403, 429]:
            print(f"[Warn] Reddit 主站返回 {resp.status}，尝试 old.reddit.com...")
            url_old = f"https://old.reddit.com/r/{subreddit}/new.json?limit={min(limit, 50)}"
            resp = StealthyFetcher.fetch(url_old, headless=True, network_idle=True)
        
        if resp.status != 200:
            print(f"[Warn] Reddit 返回状态码 {resp.status}")
            # Fallback to requests if Scrapling fails (sometimes simpler is better for JSON API)
            print("[Info] 尝试降级使用 requests 库...")
            try:
                import requests
                headers = {
                    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
                }
                r = requests.get(url, headers=headers, timeout=10)
                if r.status_code == 200:
                    j = r.json()
                    # Skip Scrapling parsing logic below and jump to item processing
                    items = j.get("data", {}).get("children", [])
                    # ... reuse processing loop logic ...
                    # To avoid duplicating code, we will set items here and let the loop run
                else:
                    return []
            except Exception as e:
                print(f"[Warn] requests 降级尝试也失败: {e}")
                return []
        else:
            # 尝试解析 JSON
            # Scrapling 的 Response 对象可能有 json() 方法，或者我们需要从 text 解析
            import json
            try:
                # 尝试直接解析 text，因为 StealthyFetcher 可能将 JSON 包装在 pre 标签中（浏览器行为）
                # 或者直接返回原始文本
                content = resp.text
                # 有时浏览器会在 JSON 外面加 HTML 标签
                if "<body>" in content or "<pre>" in content:
                    # 尝试提取 body 文本
                    content = resp.css('body').text or resp.css('pre').text or content
                    
                j = json.loads(content)
                items = j.get("data", {}).get("children", [])
            except Exception as json_err:
                print(f"[Warn] Reddit JSON 解析失败: {json_err}")
                return []

        for it in items:
            if len(data) >= limit: break
                
            d = it.get("data", {})
            post_id = d.get("id")
            title = d.get("title", "")
            selftext = d.get("selftext", "")
            
            full_text = title
            if selftext:
                full_text = f"{title}\n{selftext}"
            
            data.append({
                "native_id": d.get("name") or post_id,
                "parent_id": None,
                "text": full_text,
                "author_uid": d.get("author_fullname") or d.get("author") or "",
                "author_name": d.get("author") or "",
                "platform": "reddit",
                "created_at": d.get("created_utc", 0),
                "interactions": {"upvotes": d.get("ups", 0), "replies": d.get("num_comments", 0)},
                "type": "post"
            })
            
    except Exception as e:
        print(f"Reddit Scrapling 抓取失败: {e}")
        
    return normalizer.normalize_all(data)
