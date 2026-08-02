"""
CSQAQ 饰品近三年价格数据获取脚本
自动打开浏览器 → 选择近3年时间范围 → 获取API数据 → 保存CSV
"""
import subprocess, json, csv, re, time, sys
from datetime import datetime

def run(cmd, timeout=30):
    """执行 playwright-cli 命令并返回输出"""
    print(f"  ▶ {cmd}")
    result = subprocess.run(
        cmd, shell=True, capture_output=True, text=True, timeout=timeout
    )
    if result.returncode != 0 and "Error" in result.stderr:
        print(f"  ⚠ stderr: {result.stderr[:200]}")
    return result.stdout + result.stderr

def wait_for_load(timeout_sec=15):
    """等待页面加载完成，通过检查 body 文本长度判断"""
    for i in range(timeout_sec):
        out = run('playwright-cli eval "document.body.innerText.length"', 10)
        val = extract_result(out)
        if val and val.isdigit() and int(val) > 500:
            print(f"  ✅ 页面已加载 (≈{val} chars)")
            return True
        print(f"  ⏳ 等待加载... ({i+1}s)")
        time.sleep(1)
    print("  ⚠ 页面加载超时，继续尝试")
    return False

def get_chart_request_number():
    """从 requests 列表中找出最新的 chart API 请求编号"""
    out = run("playwright-cli requests", 10)
    chart_requests = re.findall(r'^(\d+)\.\s+\[POST\].*?/api/v1/info/chart', out, re.MULTILINE)
    if chart_requests:
        last = int(chart_requests[-1])
        print(f"  🔍 找到 chart API 请求: #{last}")
        return last
    print("  ⚠ 未找到 chart API 请求")
    return None

def get_response_data(req_num):
    """获取 API 响应并解析 JSON"""
    out = run(f"playwright-cli response-body {req_num}", 15)
    # Extract JSON from output (command result comes after "### Result")
    json_match = re.search(r'### Result\n({.*})', out, re.DOTALL)
    if json_match:
        return json.loads(json_match.group(1))
    # Try parsing entire output as JSON
    try:
        return json.loads(out.strip())
    except:
        print("  ⚠ 无法解析JSON响应")
        print(out[:500])
        return None

def save_to_csv(data, item_name, filename):
    """将API数据保存为CSV"""
    ts = data['timestamp']
    prices = data['main_data']
    volumes = data['num_data']
    
    with open(filename, 'w', newline='', encoding='utf-8-sig') as f:
        w = csv.writer(f)
        w.writerow(['日期', 'BUFF出售价(￥)', '在售数(件)'])
        for t, p, v in zip(ts, prices, volumes):
            dt = datetime.fromtimestamp(t / 1000).strftime('%Y-%m-%d')
            w.writerow([dt, p, int(v)])
    
    first = datetime.fromtimestamp(ts[0]/1000).strftime('%Y-%m-%d')
    last = datetime.fromtimestamp(ts[-1]/1000).strftime('%Y-%m-%d')
    print(f"\n  ✅ CSV 已保存: {filename}")
    print(f"  📊 饰品: {item_name}")
    print(f"  📅 范围: {first} ~ {last} ({len(ts)} 条数据)")
    print(f"  💰 价格: {min(prices):.2f}￥ ~ {max(prices):.2f}￥ | 最新 {prices[-1]:.2f}￥")

def extract_result(raw):
    """从 playwright-cli eval 输出中提取 Result 内容"""
    m = re.search(r'### Result\n"?(.*?)"?\n### ', raw, re.DOTALL)
    if m:
        return m.group(1).strip().strip('"')
    return ''

def get_item_name(url):
    """从页面获取饰品名称"""
    # 先尝试从 h3 元素获取
    out = run('playwright-cli eval "document.querySelector(\'h3\')?.innerText || \'not found\'"', 10)
    name = extract_result(out)
    if name and name != 'not found' and len(name) < 50:
        return name
    
    # 退而求其次从 title 获取
    out = run('playwright-cli eval "document.title"', 10)
    name = extract_result(out)
    m = re.search(r'^(.+?)-CS2', name)
    if m:
        return m.group(1).strip()
    
    return f"item_{url.split('/')[-1]}"

# ============ Main ============
def main(url):
    print("=" * 60)
    print(f"🔫 CSQAQ 饰品价格数据获取")
    print(f"📎 URL: {url}")
    print("=" * 60)
    
    # Step 1: 打开浏览器
    print("\n[Step 1/6] 打开浏览器...")
    run(f'playwright-cli open {url} --headed --persistent', 30)
    time.sleep(2)
    
    # Step 2: 等待页面加载
    print("\n[Step 2/6] 等待页面加载...")
    time.sleep(3)  # 初始等待JS渲染
    wait_for_load(15)
    
    # 获取饰品名称
    item_name = get_item_name(url)
    print(f"  🏷️ 饰品: {item_name}")
    
    # Step 3: 选择"近3年"时间范围
    print("\n[Step 3/6] 检查时间范围...")
    time.sleep(2)
    
    body = run('playwright-cli eval "document.body.innerText"', 10)
    
    if '近3年' in body and ('出售价BUFF近3年' in body or '出售价' in body):
        print('  ✅ 已是近3年范围，无需切换')
    else:
        print('  🔄 切换时间范围到近3年...')
        # 点击时间范围下拉按钮
        out = run("playwright-cli click \"button:has(span:has-text('近1个月'))\"", 10)
        time.sleep(1)
        
        # 从下拉菜单中选择近3年
        out = run('playwright-cli click "text=近3年"', 10)
        time.sleep(3)  # 等待图表重新加载
        print('  ✅ 已切换到近3年')
    
    # Step 4: 等待图表数据加载
    print("\n[Step 4/6] 等待图表数据加载...")
    time.sleep(3)  # 等待 API 请求完成
    
    # Step 5: 获取API数据
    print("\n[Step 5/6] 获取价格数据...")
    req_num = get_chart_request_number()
    if not req_num:
        print("  ⚠ 重试一次...")
        time.sleep(3)
        req_num = get_chart_request_number()
    
    if req_num:
        resp = get_response_data(req_num)
        if resp and resp.get('code') == 200 and resp.get('data'):
            data = resp['data']
            filename = f"{item_name}_BUFF近三年价格数据.csv"
            # 清理文件名中的非法字符
            filename = re.sub(r'[\\/*?:"<>|]', '', filename)
            save_to_csv(data, item_name, filename)
        else:
            print(f"  ❌ API返回异常: {resp}")
    else:
        print("  ❌ 无法获取图表数据")
    
    # Step 6: 关闭浏览器
    print("\n[Step 6/6] 关闭浏览器...")
    run("playwright-cli close", 10)
    print("\n" + "=" * 60)
    print("🏁 完成!")
    print("=" * 60)

if __name__ == '__main__':
    url = sys.argv[1] if len(sys.argv) > 1 else "https://csqaq.com/goods/6796"
    main(url)
