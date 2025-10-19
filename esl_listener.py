import time
from threading import Thread
import ESL
import httpx
from loguru import logger

HTTP_URL = f"http://127.0.0.1:10086/events/freeswitch"
EVENT_MAP ={
    "CHANNEL_CREATE":"新建通道",
    "CHANNEL_EXECUTE_COMPLETE":"播放完成",
    "CHANNEL_ORIGINATE":"呼叫发起",
    "CHANNEL_PROGRESS":"呼叫进行中",
    "CHANNEL_RINGING":"振铃中",
    "CHANNEL_ANSWER":"通话中",
    "CHANNEL_HANGUP":"通话挂断",
    "RECORD_STOP":"录音结束",
    "CHANNEL_RECORD_STOP":"录音结束",
    "DTMF":"用户按键",
    # "PLAYBACK_STOP":"播放结束",
}

EVENT_ICONS= {
    "新建通道": "🆕",
    "呼叫发起": "📞",
    "呼叫进行中": "📶",
    "振铃中": "🔔",
    "通话中": "☎️",
    "通话挂断": "📴",
    "用户按键": "🔢",
    "录音结束": "🎤",
    "播放结束": "▶️"
}


# ESL 事件订阅列表
ESL_EVENTS = (
    "CHANNEL_CREATE CHANNEL_ORIGINATE CHANNEL_PROGRESS "
    "CHANNEL_RINGING CHANNEL_ANSWER CHANNEL_HANGUP "
    "CHANNEL_RECORD_STOP RECORD_STOP DTMF"

)
# PLAYBACK_STOP: 语音播放事件结束 不是很准,不建议用,一般是获得音频长度进行判断

ESL_CUSTOM_EVENTS = "CUSTOM dtmf::dtmf"

# 统计配置
STATS_INTERVAL = 30  # 统计输出间隔（秒）
STATS_EVENT_COUNT = 100  # 每处理多少事件输出一次统计
RECONNECT_DELAY = 3  # 重连延迟（秒）


# ===================== HTTP 客户端 =====================
http_client = httpx.Client(
    timeout=10.0,
    limits=httpx.Limits(max_keepalive_connections=100, max_connections=100))

send_count = error_count = 0


def send_event(data: dict) -> bool:
    """发送事件"""
    # 如果没有row_id 且不是用户按键,直接不处理  防止fs一些没用事件给引擎管理器压力
    if  data.get('event') != "用户按键" and not data.get('row_id'):
        return False

    global send_count, error_count
    try:
        resp = http_client.post(HTTP_URL, json=data)
        send_count += 1
        return resp.status_code == 200
    except Exception as e:
        error_count += 1
        logger.error(f"❌ 发送失败: {e}  {data}")
        return False


def parse_event(e) -> dict:
    """解析事件"""
    event_name = e.getHeader("Event-Name")
    sid = e.getHeader("Unique-ID")
    caller = e.getHeader("variable_origination_custom_caller") or ""
    callee = e.getHeader("variable_origination_custom_callee") or ""

    # 过滤无效事件
    if not sid:
        return None

    data = {
        "event": EVENT_MAP.get(event_name, event_name),
        "sid": sid,
        "caller": caller,
        "callee": callee,
        "row_id": e.getHeader("variable_origination_custom_row_id") or "",
        "check_robot": e.getHeader("variable_origination_custom_check_robot") or "",
        "cause": e.getHeader("Hangup-Cause") or "" if event_name == "CHANNEL_HANGUP" else "",
        "data": ""
    }

    # 录音文件路径
    if event_name in {"CHANNEL_RECORD_STOP", "RECORD_STOP"}:
        data["data"] = e.getHeader("Record-File-Path") or ""

    # DTMF 按键
    elif event_name == "DTMF" or (event_name == "CUSTOM" and e.getHeader("Event-Subclass") == "dtmf::dtmf"):
        data["event"] = EVENT_MAP.get("DTMF")
        data["data"] = e.getHeader("DTMF-Digit") or ""

    return data


def event_loop(con):
    """事件循环"""
    total = 0
    while con.connected():
        try:
            e = con.recvEvent()
            if not e:
                continue

            event_data = parse_event(e)
            if not event_data:
                continue

            start = time.time()
            if send_event(event_data):
                total += 1
                emoji = EVENT_ICONS.get(event_data["event"], "📨")
                logger.info(
                    f"{emoji} {event_data['event']} [{event_data['sid']}]  "
                    f"{event_data.get('data','')} ⌛发送耗时: {(time.time() - start) * 1000:.1f}ms"
                )
                # 每 N 个事件输出统计
                if total % STATS_EVENT_COUNT == 0:
                    rate = (send_count - error_count) / max(send_count, 1) * 100
                    logger.info(f"📊 总事件: {total} | 已发: {send_count} | 失败: {error_count} | 成功率: {rate:.1f}%")

        except Exception as e:
            logger.error(f"❌ 事件异常: {e}")
            break


def stats_worker():
    """统计线程"""
    while True:
        time.sleep(STATS_INTERVAL)
        rate = (send_count - error_count) / max(send_count, 1) * 100
        logger.info(f"📊 已发: {send_count} | 失败: {error_count} | 成功率: {rate:.1f}%")


def start_listener(start_wait_time=2):
    """启动监听器"""
    time.sleep(start_wait_time)
    logger.info("🚀 实时事件监听器启动（HTTP 零延迟模式）")
    Thread(target=stats_worker, daemon=True).start()

    while True:
        con = None
        try:
            logger.info("🔌 连接 FreeSWITCH ESL...")
            con = ESL.ESLconnection('127.0.0.1', 8021, 'ClueCon')

            if not con.connected():
                logger.error(f"❌ 连接失败，{RECONNECT_DELAY}秒后重试...")
                time.sleep(RECONNECT_DELAY)
                continue

            logger.info("✅ ESL 已连接")
            con.events("json", ESL_EVENTS)
            con.events("json", ESL_CUSTOM_EVENTS)
            logger.info("✅ 已订阅事件，等待数据...")

            event_loop(con)
            logger.warning("⚠️ 事件循环退出，准备重连...")

        except KeyboardInterrupt:
            logger.info("👋 退出")
            break
        except Exception as e:
            logger.error(f"❌ 异常: {e}")
        finally:
            if con:
                try:
                    con.disconnect()
                except:
                    pass
            time.sleep(RECONNECT_DELAY)


if __name__ == "__main__":
    try:
        start_listener()
    except KeyboardInterrupt:
        logger.info("👋 收到退出信号")