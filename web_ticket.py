from flask import Flask, render_template_string, request, jsonify, Response
import redis
import json
import time
from collections import deque
import os  # 🔥 雲端部署新增

app = Flask(__name__)

# 🔥 雲端 / 本地 Redis 連線（自動偵測環境變數）
import os
import redis

# 優先使用環境變數 REDIS_URL（例如 Render 上設定的 Upstash rediss:// URL）
# 若沒有設定，才退回本地 redis://localhost:6380
REDIS_URL = os.environ.get('REDIS_URL', 'redis://localhost:6380')

# 如果是 Upstash 這類雲端 TLS 服務，建議在環境變數裡使用 rediss:// 開頭
# 例如：rediss://default:password@infinite-porpoise-9331.upstash.io:6379
r = redis.from_url(
    REDIS_URL,
    decode_responses=True
)

# 🔥 全域事件緩存（簡單可靠）
recent_events = deque(maxlen=10)

QUEUES = {'single': 'single_queue', 'group': 'group_queue'}
GLOBAL_COUNTER_KEY = 'global_counter'

# =================== 使用者頁面 ===================
USER_HTML = '''
<!DOCTYPE html>
<html>
<head>
    <title>北商學餐叫號系統</title>
    <meta charset="UTF-8">
    <style>
        * { margin: 0; padding: 0; box-sizing: border-box; }
        body { 
            font-family: 'Microsoft JhengHei', 'Arial', sans-serif; 
            background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
            min-height: 100vh; padding: 20px;
        }
        .container { 
            max-width: 500px; margin: 0 auto; 
            background: rgba(255,255,255,0.95); padding: 40px; 
            border-radius: 25px; box-shadow: 0 25px 50px rgba(0,0,0,0.15);
            text-align: center;
        }
        h1 { 
            color: #2c3e50; margin-bottom: 30px; font-size: 36px; 
            background: linear-gradient(45deg, #ff6b6b, #feca57); 
            -webkit-background-clip: text; -webkit-text-fill-color: transparent;
        }
        
        .choice-grid { display: grid; grid-template-columns: 1fr 1fr; gap: 25px; margin: 30px 0; }
        .choice-card { 
            background: white; padding: 30px; border-radius: 20px; 
            cursor: pointer; transition: all 0.3s; border: 3px solid transparent;
            box-shadow: 0 10px 30px rgba(0,0,0,0.1);
        }
        .choice-card:hover { transform: translateY(-8px); box-shadow: 0 20px 40px rgba(0,0,0,0.15); }
        .choice-card.active { border-color: #ff6b6b; background: linear-gradient(135deg, #ff6b6b, #ee5a24); color: white; }
        .choice-card h3 { font-size: 24px; margin-bottom: 10px; }
        .choice-card p { font-size: 16px; opacity: 0.9; }
        
        .people-select { display: none; margin: 25px 0; }
        .people-select.active { display: block; }
        .people-grid { display: flex; justify-content: center; gap: 20px; flex-wrap: wrap; }
        .people-btn { 
            width: 70px; height: 70px; border: 4px solid #e0e0e0; 
            border-radius: 50%; background: white; cursor: pointer; 
            font-size: 24px; font-weight: bold; transition: all 0.3s;
            box-shadow: 0 5px 15px rgba(0,0,0,0.1);
        }
        .people-btn:hover, .people-btn.active { 
            border-color: #ff6b6b; background: #ff6b6b; color: white; 
            transform: scale(1.15); box-shadow: 0 10px 25px rgba(255,107,107,0.4);
        }
        
        .ticket-btn { 
            background: linear-gradient(135deg, #ff6b6b, #ee5a24); 
            color: white; border: none; padding: 20px 60px; 
            font-size: 24px; border-radius: 50px; cursor: pointer;
            margin: 25px 0; transition: all 0.3s; display: none;
            font-weight: bold; box-shadow: 0 10px 30px rgba(255,107,107,0.3);
        }
        .ticket-btn:hover { transform: translateY(-5px); box-shadow: 0 20px 40px rgba(255,107,107,0.4); }
        
        .current-call-user {
            background: linear-gradient(135deg, #43e97b, #38f9d7); 
            color: white; padding: 25px; border-radius: 20px; margin: 25px 0;
            font-size: 28px; font-weight: bold; box-shadow: 0 15px 35px rgba(67,233,123,0.3);
            animation: pulse 2s infinite;
        }
        @keyframes pulse { 0%, 100% { transform: scale(1); } 50% { transform: scale(1.02); } }
        
        .call-notification {
            position: fixed; top: 20px; right: 20px; 
            background: linear-gradient(135deg, #ff4757, #ff3838); 
            color: white; padding: 20px 30px; border-radius: 15px;
            box-shadow: 0 15px 35px rgba(255,71,87,0.4); 
            font-size: 22px; font-weight: bold; transform: translateX(400px);
            transition: all 0.5s; z-index: 1000; max-width: 350px;
        }
        .call-notification.show { transform: translateX(0); }
        
        .status { padding: 25px; background: #f8f9fa; border-radius: 20px; margin-top: 20px; }
        .queue-stats { display: flex; justify-content: space-around; margin-top: 15px; }
        .stat-item { font-size: 20px; font-weight: bold; color: #2c3e50; }
        .ticket-number { font-size: 48px; color: #ff6b6b; font-weight: bold; margin: 15px 0; }
    </style>
</head>
<body>
    <div class="call-notification" id="call-notification">
        📢 <span id="call-text">請注意聽號</span>
    </div>
    
    <div class="container">
        <h1>🍽️ 北商學餐叫號系統</h1>
        
        <div class="current-call-user" id="current-call-user">
            目前無叫號
        </div>
        
        <div class="choice-grid">
            <div class="choice-card" onclick="selectType('single')">
                <h3>👤 單人</h3>
                <p>1人用餐</p>
            </div>
            <div class="choice-card" onclick="selectType('group')">
                <h3>👨‍👩‍👧‍👦 多人</h3>
                <p>2-5人用餐</p>
            </div>
        </div>
        
        <div class="people-select" id="people-select">
            <h3>選擇用餐人數</h3>
            <div class="people-grid">
                <div class="people-btn" onclick="selectPeople(2)">2</div>
                <div class="people-btn" onclick="selectPeople(3)">3</div>
                <div class="people-btn" onclick="selectPeople(4)">4</div>
                <div class="people-btn" onclick="selectPeople(5)">5</div>
            </div>
        </div>
        
        <button class="ticket-btn" id="draw-btn" onclick="drawTicket()">🎫 抽取號碼</button>
        
        <div class="status" id="status">
            <h3>📊 目前等待狀況</h3>
            <div class="queue-stats">
                <div class="stat-item">單人: <span id="single-waiting">0</span></div>
                <div class="stat-item">多人: <span id="group-waiting">0</span></div>
            </div>
        </div>
    </div>

    <script>
        let selectedType = null, selectedPeople = null;
        
        const eventSource = new EventSource('/events');
        eventSource.onmessage = function(event) {
            const data = JSON.parse(event.data);
            console.log('✅ 收到叫號:', data.ticket);
            showCallNotification(data.ticket);
            updateCurrentCall(data.ticket);
            updateStatus();
        };
        eventSource.onerror = function() {
            console.log('SSE 重新連線中...');
            setTimeout(() => location.reload(), 5000);
        };
        
        function showCallNotification(ticket) {
            document.getElementById('call-text').textContent = `${ticket} 到櫃台！`;
            document.getElementById('call-notification').classList.add('show');
            setTimeout(() => document.getElementById('call-notification').classList.remove('show'), 8000);
        }
        
        function updateCurrentCall(ticket) {
            document.getElementById('current-call-user').textContent = `請 ${ticket} 到櫃台報到！`;
        }
        
        function selectType(type) {
            document.querySelectorAll('.choice-card').forEach(card => card.classList.remove('active'));
            event.target.classList.add('active');
            selectedType = type;
            document.getElementById('people-select').classList.toggle('active', type === 'group');
            document.getElementById('draw-btn').style.display = type === 'single' ? 'block' : 'none';
            selectedPeople = null;
            document.querySelectorAll('.people-btn').forEach(btn => btn.classList.remove('active'));
        }
        
        function selectPeople(people) {
            selectedPeople = people;
            document.querySelectorAll('.people-btn').forEach(btn => btn.classList.remove('active'));
            event.target.classList.add('active');
            document.getElementById('draw-btn').style.display = 'block';
        }
        
        function updateStatus() {
            fetch('/status').then(r=>r.json()).then(data => {
                document.getElementById('single-waiting').textContent = data.queues.single || 0;
                document.getElementById('group-waiting').textContent = data.queues.group || 0;
            }).catch(e => console.log('狀態更新:', e));
        }
        
        function drawTicket() {
            let url = '/draw/' + selectedType;
            if (selectedType === 'group' && selectedPeople) url += '/' + selectedPeople;
            fetch(url, {method: 'POST'}).then(r=>r.json()).then(data => {
                document.getElementById('status').innerHTML = `
                    <h3>✅ 抽號成功！</h3>
                    <div class="ticket-number">${data.ticket}</div>
                    <p>等待人數：${data.waiting} 人</p>
                    <div class="queue-stats" style="margin-top: 20px;">
                        <div class="stat-item">單人: ${data.queues.single || 0}</div>
                        <div class="stat-item">多人: ${data.queues.group || 0}</div>
                    </div>
                `;
            });
        }
        
        setInterval(updateStatus, 2000);
        updateStatus();
    </script>
</body>
</html>
'''

# =================== 管理員頁面 ===================
ADMIN_HTML = '''
<!DOCTYPE html>
<html>
<head>
    <title>北商學餐叫號系統 - 管理後台</title>
    <meta charset="UTF-8">
    <style>
        * { margin: 0; padding: 0; box-sizing: border-box; }
        body { 
            font-family: 'Microsoft JhengHei', 'Arial', sans-serif; 
            background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
            min-height: 100vh; padding: 20px;
        }
        .container { 
            max-width: 1200px; margin: 0 auto; 
            background: rgba(255,255,255,0.95); padding: 40px; 
            border-radius: 25px; box-shadow: 0 25px 50px rgba(0,0,0,0.15);
        }
        h1 { color: #2c3e50; text-align: center; margin-bottom: 40px; font-size: 42px; }
        
        .current-call { 
            font-size: 100px; color: #43e97b; text-align: center; 
            margin: 40px 0; font-weight: bold; padding: 50px; 
            background: linear-gradient(135deg, #43e97b, #38f9d7); 
            color: white; border-radius: 25px; box-shadow: 0 25px 50px rgba(67,233,123,0.3);
            animation: pulse 2s infinite;
        }
        @keyframes pulse { 0%, 100% { transform: scale(1); } 50% { transform: scale(1.02); } }
        
        .queue-section { display: grid; grid-template-columns: 1fr 1fr; gap: 40px; margin: 50px 0; }
        .queue-card { 
            background: white; padding: 40px; border-radius: 25px; 
            box-shadow: 0 15px 40px rgba(0,0,0,0.1); transition: all 0.3s;
        }
        .queue-card:hover { transform: translateY(-10px); box-shadow: 0 25px 50px rgba(0,0,0,0.15); }
        .queue-header { 
            display: flex; justify-content: space-between; align-items: center; 
            margin-bottom: 30px; padding-bottom: 20px; border-bottom: 5px solid;
        }
        .single-header { border-bottom-color: #ff6b6b; } .single-header h3 { color: #ff6b6b; }
        .group-header { border-bottom-color: #45b7d1; } .group-header h3 { color: #45b7d1; }
        
        .call-btn { 
            background: linear-gradient(135deg, #43e97b, #38f9d7); color: white; 
            border: none; padding: 25px 50px; font-size: 24px; 
            border-radius: 35px; cursor: pointer; margin: 20px 0; 
            transition: all 0.3s; width: 100%; font-weight: bold;
            box-shadow: 0 10px 30px rgba(67,233,123,0.3);
        }
        .call-btn:hover { transform: scale(1.05); box-shadow: 0 20px 40px rgba(67,233,123,0.4); }
        .clear-btn { background: linear-gradient(135deg, #ff6b6b, #ee5a24); }
        
        .queue-list { max-height: 350px; overflow-y: auto; }
        .queue-item { padding: 20px; border-bottom: 1px solid #eee; font-size: 20px; }
        .queue-count { font-size: 32px; font-weight: bold; color: #2c3e50; }
    </style>
</head>
<body>
    <div class="container">
        <h1>🔊 北商學餐叫號管理系統</h1>
        <div class="current-call" id="big-call">請選擇隊列叫號</div>
        
        <div class="queue-section">
            <div class="queue-card">
                <div class="queue-header single-header">
                    <h3>👤 單人隊列</h3>
                    <div class="queue-count" id="single-count">0</div>
                </div>
                <button class="call-btn" onclick="callNext('single')">📢 叫單人下一號</button>
                <div class="queue-list" id="single-queue">目前無人等待</div>
            </div>
            
            <div class="queue-card">
                <div class="queue-header group-header">
                    <h3>👨‍👩‍👧‍👦 多人隊列</h3>
                    <div class="queue-count" id="group-count">0</div>
                </div>
                <button class="call-btn" onclick="callNext('group')">📢 叫多人下一號</button>
                <div class="queue-list" id="group-queue">目前無人等待</div>
            </div>
        </div>
        
        <div style="text-align: center; margin-top: 60px;">
            <button class="call-btn clear-btn" onclick="clearAll()" style="padding: 30px 120px; font-size: 26px;">
                🗑️ 清空所有隊列（編號繼續）
            </button>
        </div>
    </div>

    <script>
        function updateAdmin() {
            fetch('/admin/status').then(r=>r.json()).then(data => {
                document.getElementById('single-count').textContent = data.queues.single || 0;
                document.getElementById('group-count').textContent = data.queues.group || 0;
                
                ['single', 'group'].forEach(type => {
                    const queueEl = document.getElementById(type + '-queue');
                    if (!data.queues[type + '_list'] || data.queues[type + '_list'].length === 0) {
                        queueEl.innerHTML = '<div class="queue-item" style="color:#999; font-size:18px;">目前無人等待</div>';
                    } else {
                        queueEl.innerHTML = data.queues[type + '_list'].map((ticket, i) => 
                            `<div class="queue-item">第 ${i+1} 位: ${ticket}</div>`
                        ).join('');
                    }
                });
            });
        }
        
        function callNext(type) {
            fetch('/call/' + type, {method: 'POST'}).then(r=>r.json()).then(data => {
                if (data.ticket) {
                    document.getElementById('big-call').textContent = `請 ${data.ticket} 到櫃台報到！`;
                }
                updateAdmin();
            });
        }
        
        function clearAll() {
            if(confirm('確定清空所有隊列？\\n（編號會繼續從目前數字往下排）')) {
                fetch('/clear_all', {method: 'POST'}).then(updateAdmin);
            }
        }
        
        setInterval(updateAdmin, 1000);
        updateAdmin();
    </script>
</body>
</html>
'''

# =================== SSE 端點 ===================
@app.route('/events')
def events():
    def stream():
        last_event_id = 0
        while True:
            try:
                yield f": heartbeat\n\n"
                time.sleep(1)
                
                if len(recent_events) > last_event_id:
                    for i in range(last_event_id, len(recent_events)):
                        event = recent_events[i]
                        yield f"data: {json.dumps(event)}\n\n"
                    last_event_id = len(recent_events)
                    
            except GeneratorExit:
                break
    response = Response(stream(), mimetype='text/event-stream')
    response.headers['Cache-Control'] = 'no-cache'
    response.headers['Connection'] = 'keep-alive'
    return response

# =================== API 路由 ===================
@app.route('/')
def user_page(): return render_template_string(USER_HTML)

@app.route('/admin')
def admin_page(): return render_template_string(ADMIN_HTML)

@app.route('/status')
def status():
    queues = {k: int(r.llen(v)) for k, v in QUEUES.items()}
    return jsonify({"queues": queues})

@app.route('/admin/status')
def admin_status():
    queues = {}
    for qtype, qname in QUEUES.items():
        queues[qtype] = int(r.llen(qname))
        queues[qtype + '_list'] = r.lrange(qname, 0, 9)
    return jsonify({"queues": queues})

@app.route('/draw/single', methods=['POST'])
def draw_single():
    counter = r.incr(GLOBAL_COUNTER_KEY)
    ticket_id = f"S{counter:03d}"
    r.lpush(QUEUES['single'], ticket_id)
    queues = {k: int(r.llen(v)) for k, v in QUEUES.items()}
    return jsonify({"ticket": ticket_id, "waiting": queues['single'], "queues": queues})

@app.route('/draw/group/<int:people>', methods=['POST'])
def draw_group(people):
    if people < 2 or people > 5: return jsonify({"error": "人數必須2-5人"}), 400
    counter = r.incr(GLOBAL_COUNTER_KEY)
    ticket_id = f"F{counter:03d}({people}人)"
    r.lpush(QUEUES['group'], ticket_id)
    queues = {k: int(r.llen(v)) for k, v in QUEUES.items()}
    return jsonify({"ticket": ticket_id, "waiting": queues['group'], "queues": queues})

@app.route('/call/<queue_type>', methods=['POST'])
def call_next(queue_type):
    if queue_type not in QUEUES: return jsonify({"ticket": None})
    
    ticket = r.rpop(QUEUES[queue_type])
    if ticket:
        recent_events.append({'ticket': ticket, 'queue': queue_type})
        r.set(f"current_call_{queue_type}", ticket, ex=60)
        print(f"📢 已叫號: {ticket} ✅ 前端同步")
        queues = {k: int(r.llen(v)) for k, v in QUEUES.items()}
        return jsonify({"ticket": ticket, "queues": queues})
    return jsonify({"ticket": None})

@app.route('/clear_all', methods=['POST'])
def clear_all():
    for key in QUEUES.values(): r.delete(key)
    print("🗑️ 已清空隊列（編號繼續）")
    return jsonify({"success": True})

# 🔥 雲端部署關鍵修改
if __name__ == '__main__':
    port = int(os.environ.get('PORT', 5000))
    print(f"🚀 北商學餐叫號系統啟動！")
    print(f"👤 使用者: http://localhost:{port}")
    print(f"👨‍💼 管理: http://localhost:{port}/admin")
    print(f"🔥 Redis: {REDIS_URL}")
    app.run(host='0.0.0.0', port=port, debug=False)

