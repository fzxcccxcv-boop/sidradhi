import os, sys, threading, time, random, json, logging, atexit, tempfile
from datetime import timedelta

# ═══════════════════════════════════════════════════════════════
#  🛑  DIAGNOSTIC CHECK : LIBRARY VERIFICATION
# ═══════════════════════════════════════════════════════════════
try:
    import telebot
except ImportError:
    print("\n❌  CRITICAL ERROR: The Telegram library is not installed!")
    print("👉  Please run: pip install pyTelegramBotAPI\n")
    sys.exit(1)

if not hasattr(telebot, 'TeleBot'):
    print("\n❌  CRITICAL ERROR: You have the WRONG library installed!")
    print("👉  The package is called 'pyTelegramBotAPI', not 'telebot'.")
    print("👉  Fix with:")
    print("    1. pip uninstall telebot -y")
    print("    2. pip install pyTelegramBotAPI\n")
    sys.exit(1)

# ═══════════════════════════════════════════════════════════════
#  🌸  HARDCODED CREDENTIALS  ·  OWNER BRANDING  ·  FEATURE FLAGS
# ═══════════════════════════════════════════════════════════════
OWNER_NAME    = "SID"
OWNER_IDS_RAW = "8963428089"
OWNER_IDS = set(int(x.strip()) for x in OWNER_IDS_RAW.split(",") if x.strip().isdigit())

PREFIXLESS_COMMANDS = True   #  ← set False to require / prefix again

# ⚠️ REVOKE THESE WITH @BotFather AND PASTE NEW ONES BEFORE RUNNING ⚠️
BOT_TOKENS = [
    "9162371231:AAEGCY7Ysn7DyPS-LVFCSjuJlRYRfPFA1Rc",
    "8708709816:AAGmezX4FXcU2nTRInXOXilMbq7aDP6K-1s",
    "9268497649:AAHrN4J3QkNo6UrBtcXJHHkvuasRTEZK0HA",
    "9188515952:AAHPQLsFq-5_MM5Os9u906Ic3OTaL3m24Es"
  
]

# ═══════════════════════════════════════════════════════════════
#  ✨  LOGGING  ·  STYLE CONSTANTS
# ═══════════════════════════════════════════════════════════════
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s  ✦  [%(levelname)s]  ✦  %(name)s  ➜  %(message)s",
)
logger = logging.getLogger("Radhika")

STATE_FILE       = "radhika_state.json"
STATE_LOCK       = threading.Lock()
BOT_START_TIME   = time.time()
_bot_start_times = {}
_bot_me_ids      = {}

CUTE_EMOJIS = ["🌸","💕","✨","🦋","🍓","🌷","🎀","💫","🌺","🍒","🌻","💖",
               "🌈","🫧","🧁","🌙","⭐","🍑","🪷","💗","🐾","🌼","💝","🫶","🍀"]

LINE  = "━━━━━━━━━━━━━━━━━━━━━━━━━━━━"
LINE2 = "╌╌╌╌╌╌╌╌╌╌╌╌╌╌╌╌╌╌╌╌╌╌╌╌╌╌╌╌"

def cute_emoji():
    return random.choice(CUTE_EMOJIS)

def normalize(text: str) -> str:
    text = text.strip()
    if text.startswith("/"):
        text = text[1:]
    parts = text.split(None, 1)
    if parts and "@" in parts[0]:
        parts[0] = parts[0].split("@")[0]
    return " ".join(parts)

def format_uptime(seconds: float) -> str:
    td = timedelta(seconds=int(seconds))
    bits = []
    if td.days: bits.append(f"{td.days}d")
    if td.seconds // 3600: bits.append(f"{(td.seconds // 3600)}h")
    if (td.seconds // 60) % 60: bits.append(f"{(td.seconds // 60) % 60}m")
    bits.append(f"{td.seconds % 60}s")
    return " ".join(bits)

def _send_with_backoff(call_fn):
    try:
        return call_fn()
    except telebot.apihelper.ApiTelegramException as e:
        if getattr(e, 'error_code', None) == 429:
            retry = 5
            try:
                retry = e.result_json.get("parameters", {}).get("retry_after", 5)
            except Exception:
                pass
            logger.warning(f"FloodWait {retry}s → sleeping")
            time.sleep(retry + 1)
            try:
                return call_fn()
            except Exception:
                return None
        return None
    except Exception:
        return None

# ═══════════════════════════════════════════════════════════════
#  💾  STATE PERSISTENCE  (atomic + locked)
# ═══════════════════════════════════════════════════════════════
_all_states = {}

def save_all_states():
    with STATE_LOCK:
        data = {}
        for label, state in list(_all_states.items()):
            spam = {}
            for cid in set(list(state.spam_flags) + list(state.spam_msgs)):
                spam[str(cid)] = {"active": state.spam_flags.get(cid, False),
                                  "msg":    state.spam_msgs.get(cid, ""),
                                  "delay":  state.spam_delay.get(cid, 1.0)}
            nc = {}
            for cid in set(list(state.nc_flags) + list(state.nc_names)):
                nc[str(cid)] = {"active": state.nc_flags.get(cid, False),
                                "name":   state.nc_names.get(cid, ""),
                                "delay":  state.nc_delay.get(cid, 5.0)}
            dc = {}
            for cid in set(list(state.dc_flags) + list(state.dc_descs)):
                dc[str(cid)] = {"active": state.dc_flags.get(cid, False),
                                "desc":   state.dc_descs.get(cid, ""),
                                "delay":  state.dc_delay.get(cid, 3.0)}
            data[label] = {
                "spam": spam, "nc": nc, "dc": dc,
                "subadmins": list(state.subadmins),
                "auto_delete": {str(cid): list(uids) for cid, uids in state.auto_delete.items()},
                "auto_react": {str(k): v for k, v in state.auto_react.items()},
            }
        try:
            dir_ = os.path.dirname(os.path.abspath(STATE_FILE)) or "."
            fd, tmp = tempfile.mkstemp(dir=dir_, prefix=".radhika_", suffix=".tmp")
            try:
                with os.fdopen(fd, "w") as f:
                    json.dump(data, f, indent=2)
                os.replace(tmp, STATE_FILE)
            except Exception:
                try: os.unlink(tmp)
                except Exception: pass
                raise
        except Exception as e:
            logger.warning(f"State save error: {e}")

atexit.register(save_all_states)

class BotState:
    def __init__(self):
        self.subadmins    = set()
        self.spam_flags   = {}; self.spam_threads = {}; self.spam_delay = {}; self.spam_msgs = {}
        self.nc_flags     = {}; self.nc_threads   = {}; self.nc_delay   = {}; self.nc_names  = {}
        self.dc_flags     = {}; self.dc_threads   = {}; self.dc_delay   = {}; self.dc_descs  = {}
        self.auto_delete  = {}
        self.auto_react   = {}

    def is_admin(self, user_id):
        return user_id in OWNER_IDS or user_id in self.subadmins

# ═══════════════════════════════════════════════════════════════
#  🔁  WORKERS
# ═══════════════════════════════════════════════════════════════
def spam_worker(bot, state, chat_id, text):
    try:
        while state.spam_flags.get(chat_id, False):
            _send_with_backoff(lambda: bot.send_message(chat_id, text))
            time.sleep(state.spam_delay.get(chat_id, 1.0))
    finally:
        state.spam_threads.pop(chat_id, None)

def nc_worker(bot, state, chat_id, base_name):
    try:
        while state.nc_flags.get(chat_id, False):
            _send_with_backoff(lambda: bot.set_chat_title(chat_id, f"{base_name} {cute_emoji()}"))
            time.sleep(state.nc_delay.get(chat_id, 5.0))
    finally:
        state.nc_threads.pop(chat_id, None)

def dc_worker(bot, state, chat_id, base_desc):
    try:
        while state.dc_flags.get(chat_id, False):
            _send_with_backoff(lambda: bot.set_chat_description(chat_id, f"{base_desc} {cute_emoji()}"))
            time.sleep(state.dc_delay.get(chat_id, 3.0))
    finally:
        state.dc_threads.pop(chat_id, None)

def resume_state(label, state, bot):
    if not os.path.exists(STATE_FILE):
        return
    try:
        with open(STATE_FILE) as f:
            data = json.load(f)
    except Exception:
        return
    if label not in data:
        return
    d = data[label]
    state.subadmins   = set(d.get("subadmins", []))
    state.auto_delete = {int(cid): set(uids) for cid, uids in d.get("auto_delete", {}).items()}
    state.auto_react  = {int(k): v for k, v in d.get("auto_react", {}).items() if k.lstrip("-").isdigit()}

    for cid_str, info in d.get("spam", {}).items():
        if info.get("active") and info.get("msg"):
            cid = int(cid_str)
            state.spam_delay[cid] = info.get("delay", 1.0)
            state.spam_flags[cid] = True
            state.spam_msgs[cid]  = info["msg"]
            t = threading.Thread(target=spam_worker, args=(bot, state, cid, info["msg"]), daemon=True)
            state.spam_threads[cid] = t; t.start()

    for cid_str, info in d.get("nc", {}).items():
        if info.get("active") and info.get("name"):
            cid = int(cid_str)
            state.nc_delay[cid] = info.get("delay", 5.0)
            state.nc_flags[cid] = True
            state.nc_names[cid] = info["name"]
            t = threading.Thread(target=nc_worker, args=(bot, state, cid, info["name"]), daemon=True)
            state.nc_threads[cid] = t; t.start()

    for cid_str, info in d.get("dc", {}).items():
        if info.get("active") and info.get("desc"):
            cid = int(cid_str)
            state.dc_delay[cid] = info.get("delay", 3.0)
            state.dc_flags[cid] = True
            state.dc_descs[cid] = info["desc"]
            t = threading.Thread(target=dc_worker, args=(bot, state, cid, info["desc"]), daemon=True)
            state.dc_threads[cid] = t; t.start()

# ═══════════════════════════════════════════════════════════════
#  🎨  STYLE HELPERS
# ═══════════════════════════════════════════════════════════════
def say_ok(msg):    return f"🌸  {msg}"
def say_no(msg):    return f"🚫  {msg}"
def say_info(msg):  return f"✨  {msg}"
def say_stop(msg):  return f"🌷  {msg}"

def stylish_menu(label: str) -> str:
    return (
        "\n"
        f"╭──────────────────────────────╮\n"
        f"     ✨  𝑺 𝑰 𝑫   𝑩 𝑶 𝑻  ✨\n"
        f"     ❝  𝒈𝒊𝒓𝒍𝒚  𝒂𝒔𝒔𝒊𝒔𝒕𝒂𝒏𝒕  ❞\n"
        f"╰──────────────────────────────╯\n"
        f"        •  𝑶𝒘𝒏𝒆𝒓  :  {OWNER_NAME}  •\n"
        f"        •  𝑰𝒏𝒔𝒕𝒂𝒏𝒄𝒆 :  {label}  •\n"
        f"{LINE}\n"
        "\n"
        "  ╭─❀  𝑺 𝑷 𝑨 𝑴  ❀─╮\n"
        "   ✦  /𝒔𝒑𝒂𝒎 <𝒎𝒔𝒈>        ➜  𝒔𝒕𝒂𝒓𝒕\n"
        "   ✦  /𝒔𝒑𝒂𝒎𝒐𝒇𝒇             ➜  𝒔𝒕𝒐𝒑\n"
        "   ✦  /𝒔𝒑𝒂𝒎 𝒅𝒆𝒍𝒂𝒚 <𝒎𝒔>   ➜  𝒔𝒑𝒆𝒆𝒅\n"
        "  ╰──────────────────╯\n"
        "\n"
        "  ╭─❀  𝑵 𝑨 𝑴 𝑬  𝑪 𝑯 𝑨 𝑵 𝑮 𝑬 𝑹  ❀─╮\n"
        "   ✦  /𝒏𝒄 <𝒏𝒂𝒎𝒆>          ➜  𝒔𝒕𝒂𝒓𝒕\n"
        "   ✦  /𝒏𝒄𝒐𝒇𝒇               ➜  𝒔𝒕𝒐𝒑\n"
        "   ✦  /𝒏𝒄 𝒅𝒆𝒍𝒂𝒚 <𝒎𝒔>     ➜  𝒔𝒑𝒆𝒆𝒅\n"
        "  ╰─────────────────────────╯\n"
        "\n"
        "  ╭─❀  𝑫 𝑬 𝑺 𝑪  𝑪 𝑯 𝑨 𝑵 𝑮 𝑬 𝑹  ❀─╮\n"
        "   ✦  /𝒅𝒄 <𝒅𝒆𝒔𝒄>          ➜  𝒔𝒕𝒂𝒓𝒕\n"
        "   ✦  /𝒅𝒄𝒐𝒇𝒇               ➜  𝒔𝒕𝒐𝒑\n"
        "   ✦  /𝒅𝒄 𝒅𝒆𝒍𝒂𝒚 <𝒎𝒔>     ➜  𝒔𝒑𝒆𝒆𝒅\n"
        "  ╰─────────────────────────╯\n"
        "\n"
        "  ╭─❀  𝑨 𝑼 𝑻 𝑶  𝑫 𝑬 𝑳 𝑬 𝑻 𝑬  ❀─╮\n"
        "   ✦  /𝒂𝒖𝒕𝒐_𝒅𝒆𝒍𝒆𝒕𝒆 <𝒊𝒅>  ➜  𝒐𝒏\n"
        "   ✦  /𝒂𝒖𝒕𝒐_𝒅𝒆𝒍𝒆𝒕𝒆 𝒐𝒇𝒇   ➜  𝒐𝒇𝒇\n"
        "  ╰─────────────────────────╯\n"
        "\n"
        "  ╭─❀  𝑺 𝑼 𝑩 𝑨 𝑫 𝑴 𝑰 𝑵 𝑺  ❀─╮\n"
        "   ✦  /𝒂𝒅𝒅𝒔𝒖𝒃𝒂𝒅𝒎𝒊𝒏 @𝒖𝒔𝒆𝒓\n"
        "   ✦  /𝒓𝒆𝒎𝒐𝒗𝒆𝒔𝒖𝒃𝒂𝒅𝒎𝒊𝒏 @𝒖𝒔𝒆𝒓\n"
        "   ✦  /𝒍𝒊𝒔𝒕𝒔𝒖𝒃𝒂𝒅𝒎𝒊𝒏\n"
        "  ╰───────────────────────╯\n"
        "\n"
        "  ╭─❀  𝑬 𝑿 𝑻 𝑹 𝑨 𝑺  ❀─╮\n"
        "   ✦  /𝒓𝒆𝒂𝒄𝒕 <𝒆𝒎𝒐𝒋𝒊>   ➜  𝒂𝒖𝒕𝒐 𝒓𝒆𝒂𝒄𝒕\n"
        "   ✦  /𝒔𝒕𝒐𝒑𝒓𝒆𝒂𝒄𝒕         ➜  𝒐𝒇𝒇\n"
        "   ✦  /𝒔𝒕𝒂𝒕𝒖𝒔              ➜  𝒄𝒉𝒆𝒄𝒌\n"
        "  ╰────────────────────╯\n"
        "\n"
        "  ╭─❀  𝑻 𝑶 𝑶 𝑳 𝑺  ❀─╮\n"
        "   ✦  /𝒑𝒊𝒏𝒈                  ➜  𝒉𝒆𝒂𝒍𝒕𝒉\n"
        "   ✦  /𝒊𝒅                    ➜  𝒊𝒅𝒔\n"
        "   ✦  /𝒖𝒑𝒕𝒊𝒎𝒆                ➜  𝒖𝒑 𝒕𝒊𝒎𝒆\n"
        "   ✦  /𝒔𝒕𝒂𝒕𝒔                 ➜  𝒐𝒗𝒆𝒓𝒗𝒊𝒆𝒘\n"
        "   ✦  /𝒃𝒓𝒐𝒂𝒅𝒄𝒂𝒔𝒕 <𝒎𝒔𝒈>      ➜  𝒂𝒏𝒏𝒐𝒖𝒏𝒄𝒆\n"
        "   ✦  give me admin          ➜  𝒇𝒖𝒍𝒍 𝒂𝒅𝒎𝒊𝒏\n"
        "  ╰────────────────────╯\n"
        f"{LINE}\n"
        f"        ★  𝑶𝒘𝒏𝒆𝒓  :  {OWNER_NAME}  ★\n"
        "\n"
        "  ✧  𝒃𝒐𝒏𝒖𝒔 : 𝒄𝒐𝒎𝒎𝒂𝒏𝒅𝒔 𝒘𝒐𝒓𝒌 𝒘𝒊𝒕𝒉𝒐𝒖𝒕  `/`\n"
        "        𝒆.𝒈.  `spam hello`  =  `/spam hello`\n"
    )

def stylish_status(label, chat_id, state) -> str:
    def yn(v): return "🟢 𝑶𝑵" if v else "🔴 𝑶𝑭𝑭"
    ad    = state.auto_delete.get(chat_id, set())
    react = state.auto_react.get(chat_id)
    return (
        "\n"
        f"╭──────────────────────────────╮\n"
        f"   🌸  𝑺 𝑻 𝑨 𝑻 𝑼 𝑺   𝑪 𝑨 𝑹 𝑫  🌸\n"
        f"        •  {label}  ·  {OWNER_NAME}  •\n"
        f"╰──────────────────────────────╯\n"
        f"  ✦  𝑺𝒑𝒂𝒎        :  {yn(state.spam_flags.get(chat_id))}"
        f"   ·   {state.spam_delay.get(chat_id,1.0)*1000:.0f}ms\n"
        f"  ✦  𝑵𝑪          :  {yn(state.nc_flags.get(chat_id))}"
        f"   ·   {state.nc_delay.get(chat_id,5.0)*1000:.0f}ms\n"
        f"  ✦  𝑫𝑪          :  {yn(state.dc_flags.get(chat_id))}"
        f"   ·   {state.dc_delay.get(chat_id,3.0)*1000:.0f}ms\n"
        f"  ✦  𝑨𝒖𝒕𝒐-𝑫𝒆𝒍𝒆𝒕𝒆  :  "
        f"{(str(len(ad))+' user(s)') if ad else '🔴 𝑶𝑭𝑭'}\n"
        f"  ✦  𝑨𝒖𝒕𝒐-𝑹𝒆𝒂𝒄𝒕  :  {react if react else '🔴 𝑶𝑭𝑭'}\n"
        f"  ✦  𝑺𝒖𝒃𝒂𝒅𝒎𝒊𝒏𝒔   :  {len(state.subadmins)}\n"
        f"{LINE2}\n"
    )

# ═══════════════════════════════════════════════════════════════
#  🧩  HANDLERS  (with prefix-less registration)
# ═══════════════════════════════════════════════════════════════
def register_handlers(bot: telebot.TeleBot, state: BotState, label: str):
    def admin_only(message):
        uid = message.from_user.id if message.from_user else None
        ok = uid is not None and state.is_admin(uid)
        if not ok and message.chat.type == "private":
            try:
                bot.reply_to(message, "🚫  𝑵𝒐𝒕  𝒂𝒖𝒕𝒉𝒐𝒓𝒊𝒛𝒆𝒅.")
            except Exception:
                pass
        return ok

    def save(): save_all_states()

    def _bot_is_admin(chat_id):
        try:
            me_id = _bot_me_ids.get(label)
            if me_id is None:
                me_id = bot.get_me().id
                _bot_me_ids[label] = me_id
            m = bot.get_chat_member(chat_id, me_id)
            return m.status in ("administrator", "creator")
        except Exception:
            return False

    # ── prefix-less filter factory ────────────────────────────
    def _prefixless_filter(names_lower):
        def _f(m):
            if not m.text:
                return False
            first = m.text.strip().split(None, 1)
            if not first:
                return False
            return first[0].lower() in names_lower
        return _f

    def reg(names, fn, allow_prefixless=True):
        """Register a handler under /cmd AND (optionally) bare `cmd`."""
        bot.message_handler(commands=list(names))(fn)
        if allow_prefixless and PREFIXLESS_COMMANDS:
            key = frozenset(n.lower() for n in names)
            bot.message_handler(func=_prefixless_filter(key))(fn)

    # ── /start  ·  /menu  ·  /help ────────────────────────────
    def cmd_start(message):
        if not admin_only(message):
            return
        bot.reply_to(message, stylish_menu(label))

    # ── /ping ─────────────────────────────────────────────────
    def cmd_ping(message):
        t0 = time.time()
        bot.reply_to(message, say_ok(f"🏓  𝒑𝒐𝒏𝒈  ·  {int((time.time()-t0)*1000)}ms"))

    # ── /id ───────────────────────────────────────────────────
    def cmd_id(message):
        uid = message.from_user.id if message.from_user else 0
        bot.reply_to(message,
            f"🪪  𝑼𝒔𝒆𝒓 𝑰𝑫  :  `{uid}`\n"
            f"💬  𝑪𝒉𝒂𝒕 𝑰𝑫  :  `{message.chat.id}`",
            parse_mode="Markdown")

    # ── /uptime ───────────────────────────────────────────────
    def cmd_uptime(message):
        if not admin_only(message): return
        start = _bot_start_times.get(label, BOT_START_TIME)
        bot.reply_to(message, say_info(f"⏱  𝑼𝒑𝒕𝒊𝒎𝒆  ➜  `{format_uptime(time.time()-start)}`"),
                     parse_mode="Markdown")

    # ── /stats ────────────────────────────────────────────────
    def cmd_stats(message):
        if message.from_user.id not in OWNER_IDS: return
        a_spam = sum(1 for v in state.spam_flags.values() if v)
        a_nc   = sum(1 for v in state.nc_flags.values()   if v)
        a_dc   = sum(1 for v in state.dc_flags.values()   if v)
        ad_n   = sum(len(u) for u in state.auto_delete.values())
        bot.reply_to(message,
            f"\n📊  𝑺 𝑻 𝑨 𝑻 𝑺  ·  {label}\n"
            f"{LINE2}\n"
            f"  ✦  𝑨𝒄𝒕𝒊𝒗𝒆 𝑺𝒑𝒂𝒎  :  {a_spam}\n"
            f"  ✦  𝑨𝒄𝒕𝒊𝒗𝒆 𝑵𝑪    :  {a_nc}\n"
            f"  ✦  𝑨𝒄𝒕𝒊𝒗𝒆 𝑫𝑪    :  {a_dc}\n"
            f"  ✦  𝑨𝒖𝒕𝒐-𝑫𝒆𝒍𝒆𝒕𝒆  :  {ad_n} 𝒖𝒔𝒆𝒓𝒔\n"
            f"  ✦  𝑨𝒖𝒕𝒐-𝑹𝒆𝒂𝒄𝒕  :  {len(state.auto_react)}\n"
            f"  ✦  𝑺𝒖𝒃𝒂𝒅𝒎𝒊𝒏𝒔   :  {len(state.subadmins)}\n"
        )

    # ── /broadcast  (owner) ───────────────────────────────────
    def cmd_broadcast(message):
        if message.from_user.id not in OWNER_IDS: return
        text = normalize(message.text)
        parts = text.split(None, 1)
        if len(parts) < 2 or not parts[1].strip():
            bot.reply_to(message, say_no("𝑼𝒔𝒂𝒈𝒆 :  /broadcast <message>")); return
        msg = parts[1].strip()
        chats = set()
        chats.update(k for k, v in state.spam_flags.items() if v)
        chats.update(k for k, v in state.nc_flags.items()   if v)
        chats.update(k for k, v in state.dc_flags.items()   if v)
        chats.update(state.auto_delete.keys())
        chats.update(state.auto_react.keys())
        chats.discard(message.chat.id)
        ok = fail = 0
        for cid in chats:
            r = _send_with_backoff(lambda c=cid: bot.send_message(c, f"📢  {msg}"))
            if r: ok += 1
            else: fail += 1
            time.sleep(0.15)
        bot.reply_to(message, say_ok(f"𝑩𝒓𝒐𝒂𝒅𝒄𝒂𝒔𝒕  𝒅𝒐𝒏𝒆  ·  ✓{ok}  ✗{fail}"))

    # ── /givemeadmin  ·  "give me admin" ──────────────────────
    def cmd_givemeadmin(message):
        if not message.from_user or message.from_user.id not in OWNER_IDS:
            return
        if message.chat.type == "private":
            bot.reply_to(message, say_no("𝑻𝒉𝒊𝒔  𝒐𝒏𝒍𝒚  𝒘𝒐𝒓𝒌𝒔  𝒊𝒏  𝒈𝒓𝒐𝒖𝒑𝒔 🌸"))
            return

        chat_id = message.chat.id
        target_id = message.from_user.id

        try:
            me_id = _bot_me_ids.get(label)
            if me_id is None:
                me_id = bot.get_me().id
                _bot_me_ids[label] = me_id
            bot_member = bot.get_chat_member(chat_id, me_id)
        except Exception:
            bot.reply_to(message, say_no("𝑪𝒐𝒖𝒍𝒅 𝒏𝒐𝒕 𝒄𝒉𝒆𝒄𝒌 𝒎𝒚 𝒂𝒅𝒎𝒊𝒏 𝒔𝒕𝒂𝒕𝒖𝒔."))
            return

        if bot_member.status not in ("administrator", "creator"):
            bot.reply_to(message, say_no("𝑰 𝒏𝒆𝒆𝒅 𝒂𝒅𝒎𝒊𝒏 𝒓𝒊𝒈𝒉𝒕𝒔 𝒊𝒏 𝒕𝒉𝒊𝒔 𝒈𝒓𝒐𝒖𝒑 𝒇𝒊𝒓𝒔𝒕."))
            return

        if bot_member.status == "administrator" and not getattr(bot_member, "can_promote_members", False):
            bot.reply_to(message, say_no("𝑰 𝒏𝒆𝒆𝒅 '𝑨𝒅𝒅 𝑵𝒆𝒘 𝑨𝒅𝒎𝒊𝒏𝒔' 𝒑𝒆𝒓𝒎𝒊𝒔𝒔𝒊𝒐𝒏 𝒕𝒐 𝒑𝒓𝒐𝒎𝒐𝒕𝒆 𝒚𝒐𝒖."))
            return

        try:
            target_member = bot.get_chat_member(chat_id, target_id)
            if target_member.status == "creator":
                bot.reply_to(message, say_info("𝒀𝒐𝒖 𝒂𝒓𝒆 𝒂𝒍𝒓𝒆𝒂𝒅𝒚 𝒕𝒉𝒆 𝒈𝒓𝒐𝒖𝒑 𝒐𝒘𝒏𝒆𝒓 👑"))
                return
        except Exception:
            pass

        is_creator = bot_member.status == "creator"
        perms = {
            "can_manage_chat":        True if is_creator else bool(getattr(bot_member, "can_manage_chat", True)),
            "can_delete_messages":    True if is_creator else bool(getattr(bot_member, "can_delete_messages", True)),
            "can_manage_video_chats": True if is_creator else bool(getattr(bot_member, "can_manage_video_chats", True)),
            "can_restrict_members":   True if is_creator else bool(getattr(bot_member, "can_restrict_members", True)),
            "can_promote_members":    True if is_creator else bool(getattr(bot_member, "can_promote_members", True)),
            "can_change_info":        True if is_creator else bool(getattr(bot_member, "can_change_info", True)),
            "can_invite_users":       True if is_creator else bool(getattr(bot_member, "can_invite_users", True)),
            "can_pin_messages":       True if is_creator else bool(getattr(bot_member, "can_pin_messages", True)),
        }
        if is_creator or getattr(bot_member, "can_manage_topics", None) is True:
            perms["can_manage_topics"] = True

        try:
            bot.promote_chat_member(
                chat_id,
                target_id,
                is_anonymous=False,
                **perms,
            )
            bot.reply_to(
                message,
                say_ok(
                    f"𝑭𝒖𝒍𝒍  𝒂𝒅𝒎𝒊𝒏  𝒈𝒓𝒂𝒏𝒕𝒆𝒅  👑✨\n"
                    f"     ✦  𝒖𝒔𝒆𝒓 𝑰𝑫  :  `{target_id}`"
                ),
                parse_mode="Markdown",
            )
        except Exception as e:
            bot.reply_to(message, say_no(f"𝑭𝒂𝒊𝒍𝒆𝒅 𝒕𝒐 𝒑𝒓𝒐𝒎𝒐𝒕𝒆  ➜  {e}"))

    # ── /spam ─────────────────────────────────────────────────
    def cmd_spam(message):
        if not admin_only(message): return
        chat_id = message.chat.id
        text = normalize(message.text)
        if text.lower() == "spam off":
            state.spam_flags[chat_id] = False
            state.spam_msgs.pop(chat_id, None); save()
            bot.reply_to(message, say_stop("𝑺𝒑𝒂𝒎  𝒔𝒕𝒐𝒑𝒑𝒆𝒅  ·  𝒓𝒆𝒔𝒕𝒊𝒏𝒈  𝒏𝒐𝒘  💤"))
            return
        if text.lower().startswith("spam delay"):
            parts = text.split()
            if len(parts) >= 3 and parts[2].isdigit():
                state.spam_delay[chat_id] = int(parts[2]) / 1000.0; save()
                bot.reply_to(message, say_info(f"𝑺𝒑𝒂𝒎  𝒔𝒑𝒆𝒆𝒅  ➜  `{parts[2]}ms`"))
            else:
                bot.reply_to(message, say_no("𝑼𝒔𝒂𝒈𝒆 :  /spam delay <ms>"))
            return
        parts = text.split(" ", 1)
        if len(parts) < 2 or not parts[1].strip():
            bot.reply_to(message, say_no("𝑼𝒔𝒂𝒈𝒆 :  /spam <message>")); return
        spam_msg = parts[1].strip()
        state.spam_flags[chat_id] = False; time.sleep(0.1)
        state.spam_flags[chat_id] = True
        state.spam_msgs[chat_id] = spam_msg; save()
        t = threading.Thread(target=spam_worker, args=(bot, state, chat_id, spam_msg), daemon=True)
        state.spam_threads[chat_id] = t; t.start()
        bot.reply_to(message,
            say_ok(f"𝑺𝒑𝒂𝒎  𝒔𝒕𝒂𝒓𝒕𝒆𝒅  ✨\n"
                   f"     ✦  𝒎𝒆𝒔𝒔𝒂𝒈𝒆  :  `{spam_msg}`\n"
                   f"     ✦  𝒔𝒕𝒐𝒑      :  /spamoff"))

    # ── /spamoff ──────────────────────────────────────────────
    def cmd_spamoff(message):
        if not admin_only(message): return
        state.spam_flags[message.chat.id] = False
        state.spam_msgs.pop(message.chat.id, None); save()
        bot.reply_to(message, say_stop("𝑺𝒑𝒂𝒎  𝒔𝒕𝒐𝒑𝒑𝒆𝒅  ·  💤"))

    # ── /nc ───────────────────────────────────────────────────
    def cmd_nc(message):
        if not admin_only(message): return
        if message.chat.type == "private":
            bot.reply_to(message, say_no("𝑵𝑪  𝒐𝒏𝒍𝒚  𝒘𝒐𝒓𝒌𝒔  𝒊𝒏  𝒈𝒓𝒐𝒖𝒑𝒔 🌸")); return
        chat_id = message.chat.id
        text = normalize(message.text)
        if text.lower() == "nc off":
            state.nc_flags[chat_id] = False
            state.nc_names.pop(chat_id, None); save()
            bot.reply_to(message, say_stop("𝑵𝑪  𝒔𝒕𝒐𝒑𝒑𝒆𝒅  ·  💤")); return
        if text.lower().startswith("nc delay"):
            parts = text.split()
            if len(parts) >= 3 and parts[2].isdigit():
                new_ms = int(parts[2])
                state.nc_delay[chat_id] = new_ms / 1000.0; save()
                warn = "  ⚠️ 𝒃𝒆𝒍𝒐𝒘 3000ms 𝒎𝒂𝒚 𝒕𝒓𝒊𝒈𝒈𝒆𝒓 𝒇𝒍𝒐𝒐𝒅-𝒘𝒂𝒊𝒕" if new_ms < 3000 else ""
                bot.reply_to(message, say_info(f"𝑵𝑪  𝒔𝒑𝒆𝒆𝒅  ➜  `{new_ms}ms`{warn}"),
                             parse_mode="Markdown")
            else:
                bot.reply_to(message, say_no("𝑼𝒔𝒂𝒈𝒆 :  /nc delay <ms>"))
            return
        parts = text.split(" ", 1)
        if len(parts) < 2 or not parts[1].strip():
            bot.reply_to(message, say_no("𝑼𝒔𝒂𝒈𝒆 :  /nc <name>")); return
        if not _bot_is_admin(chat_id):
            bot.reply_to(message, say_no("🚫  𝑰 𝒏𝒆𝒆𝒅 𝒂𝒅𝒎𝒊𝒏 𝒓𝒊𝒈𝒉𝒕𝒔 𝒕𝒐 𝒄𝒉𝒂𝒏𝒈𝒆 𝒕𝒊𝒕𝒍𝒆.")); return
        base_name = parts[1].strip()
        state.nc_flags[chat_id] = False; time.sleep(0.1)
        state.nc_flags[chat_id] = True
        state.nc_names[chat_id] = base_name; save()
        t = threading.Thread(target=nc_worker, args=(bot, state, chat_id, base_name), daemon=True)
        state.nc_threads[chat_id] = t; t.start()
        bot.reply_to(message,
            say_ok(f"𝑵𝒂𝒎𝒆  𝑪𝒉𝒂𝒏𝒈𝒆𝒓  𝒔𝒕𝒂𝒓𝒕𝒆𝒅  💖\n"
                   f"     ✦  𝒃𝒂𝒔𝒆  :  `{base_name}`\n"
                   f"     ✦  𝒔𝒕𝒐𝒑   :  /ncoff"))

    # ── /ncoff ────────────────────────────────────────────────
    def cmd_ncoff(message):
        if not admin_only(message): return
        state.nc_flags[message.chat.id] = False
        state.nc_names.pop(message.chat.id, None); save()
        bot.reply_to(message, say_stop("𝑵𝑪  𝒔𝒕𝒐𝒑𝒑𝒆𝒅  ·  💤"))

    # ── /dc ───────────────────────────────────────────────────
    def cmd_dc(message):
        if not admin_only(message): return
        if message.chat.type == "private":
            bot.reply_to(message, say_no("𝑫𝑪  𝒐𝒏𝒍𝒚  𝒘𝒐𝒓𝒌𝒔  𝒊𝒏  𝒈𝒓𝒐𝒖𝒑𝒔 🌸")); return
        chat_id = message.chat.id
        text = normalize(message.text)
        if text.lower() == "dc off":
            state.dc_flags[chat_id] = False
            state.dc_descs.pop(chat_id, None); save()
            bot.reply_to(message, say_stop("𝑫𝑪  𝒔𝒕𝒐𝒑𝒑𝒆𝒅  ·  💤")); return
        if text.lower().startswith("dc delay"):
            parts = text.split()
            if len(parts) >= 3 and parts[2].isdigit():
                state.dc_delay[chat_id] = int(parts[2]) / 1000.0; save()
                bot.reply_to(message, say_info(f"𝑫𝑪  𝒔𝒑𝒆𝒆𝒅  ➜  `{parts[2]}ms`"))
            else:
                bot.reply_to(message, say_no("𝑼𝒔𝒂𝒈𝒆 :  /dc delay <ms>"))
            return
        parts = text.split(" ", 1)
        if len(parts) < 2 or not parts[1].strip():
            bot.reply_to(message, say_no("𝑼𝒔𝒂𝒈𝒆 :  /dc <description>")); return
        if not _bot_is_admin(chat_id):
            bot.reply_to(message, say_no("🚫  𝑰 𝒏𝒆𝒆𝒅 𝒂𝒅𝒎𝒊𝒏 𝒓𝒊𝒈𝒉𝒕𝒔 𝒕𝒐 𝒄𝒉𝒂𝒏𝒈𝒆 𝒅𝒆𝒔𝒄.")); return
        base_desc = parts[1].strip()
        state.dc_flags[chat_id] = False; time.sleep(0.1)
        state.dc_flags[chat_id] = True
        state.dc_descs[chat_id] = base_desc; save()
        t = threading.Thread(target=dc_worker, args=(bot, state, chat_id, base_desc), daemon=True)
        state.dc_threads[chat_id] = t; t.start()
        bot.reply_to(message,
            say_ok("𝑫𝒆𝒔𝒄  𝑪𝒉𝒂𝒏𝒈𝒆𝒓  𝒔𝒕𝒂𝒓𝒕𝒆𝒅  💖\n"
                   "     ✦  𝒔𝒕𝒐𝒑  :  /dcoff"))

    # ── /dcoff ────────────────────────────────────────────────
    def cmd_dcoff(message):
        if not admin_only(message): return
        state.dc_flags[message.chat.id] = False
        state.dc_descs.pop(message.chat.id, None); save()
        bot.reply_to(message, say_stop("𝑫𝑪  𝒔𝒕𝒐𝒑𝒑𝒆𝒅  ·  💤"))

    # ── /auto_delete ──────────────────────────────────────────
    def cmd_auto_delete(message):
        if not admin_only(message): return
        if message.chat.type == "private":
            bot.reply_to(message, say_no("𝑨𝒖𝒕𝒐-𝑫𝒆𝒍𝒆𝒕𝒆  𝒐𝒏𝒍𝒚  𝒘𝒐𝒓𝒌𝒔  𝒊𝒏  𝒈𝒓𝒐𝒖𝒑𝒔 🌸")); return
        chat_id = message.chat.id
        parts = message.text.strip().split(None, 1)
        arg = parts[1].strip() if len(parts) > 1 else ""
        if arg.lower() == "off" or arg == "":
            state.auto_delete.pop(chat_id, None); save()
            bot.reply_to(message, say_stop("𝑨𝒖𝒕𝒐-𝑫𝒆𝒍𝒆𝒕𝒆  𝒅𝒊𝒔𝒂𝒃𝒍𝒆𝒅  ·  💤")); return
        try:
            target_id = int(arg)
            state.auto_delete.setdefault(chat_id, set()).add(target_id); save()
            bot.reply_to(message, say_info(f"𝑨𝒖𝒕𝒐-𝑫𝒆𝒍𝒆𝒕𝒆  ➜  `{target_id}`"), parse_mode="Markdown")
        except ValueError:
            bot.reply_to(message, say_no("𝑼𝒔𝒂𝒈𝒆 :  /auto_delete <user_id>"))

    # ── /status ───────────────────────────────────────────────
    def cmd_status(message):
        if not admin_only(message): return
        bot.reply_to(message, stylish_status(label, message.chat.id, state))

    # ── /react  ·  /stopreact ─────────────────────────────────
    def cmd_react(message):
        if not admin_only(message): return
        parts = message.text.strip().split(None, 1)
        if len(parts) < 2 or not parts[1].strip():
            bot.reply_to(message, say_no("𝑼𝒔𝒂𝒈𝒆 :  /react <emoji>")); return
        state.auto_react[message.chat.id] = parts[1].strip(); save()
        bot.reply_to(message, say_info(f"𝑨𝒖𝒕𝒐-𝑹𝒆𝒂𝒄𝒕  ➜  {parts[1].strip()}"))

    def cmd_stopreact(message):
        if not admin_only(message): return
        state.auto_react.pop(message.chat.id, None); save()
        bot.reply_to(message, say_stop("𝑨𝒖𝒕𝒐-𝑹𝒆𝒂𝒄𝒕  𝒐𝒇𝒇  ·  💤"))

    # ── subadmins ─────────────────────────────────────────────
    def cmd_addsubadmin(message):
        if message.from_user.id not in OWNER_IDS: return
        parts = message.text.split(None, 1)
        if len(parts) < 2:
            bot.reply_to(message, say_no("𝑼𝒔𝒂𝒈𝒆 :  /addsubadmin @username  |  <user_id>")); return
        target = parts[1].strip().lstrip("@")
        try:
            uid = int(target)
            state.subadmins.add(uid); save()
            bot.reply_to(message, say_ok(f"`{uid}`  𝒂𝒅𝒅𝒆𝒅  𝒂𝒔  𝒔𝒖𝒃𝒂𝒅𝒎𝒊𝒏 ✨"), parse_mode="Markdown")
        except ValueError:
            try:
                member = bot.get_chat_member(message.chat.id, target)
                state.subadmins.add(member.user.id); save()
                bot.reply_to(message, say_ok(f"@{target}  𝒂𝒅𝒅𝒆𝒅  𝒂𝒔  𝒔𝒖𝒃𝒂𝒅𝒎𝒊𝒏 ✨"))
            except Exception:
                bot.reply_to(message, say_no(f"𝑪𝒐𝒖𝒍𝒅 𝒏𝒐𝒕 𝒇𝒊𝒏𝒅  '{target}'  ·  𝒖𝒔𝒆  𝒏𝒖𝒎𝒆𝒓𝒊𝒄  𝑰𝑫"))

    def cmd_removesubadmin(message):
        if message.from_user.id not in OWNER_IDS: return
        parts = message.text.split(None, 1)
        if len(parts) < 2:
            bot.reply_to(message, say_no("𝑼𝒔𝒂𝒈𝒆 :  /removesubadmin @username  |  <user_id>")); return
        target = parts[1].strip().lstrip("@")
        try:
            uid = int(target)
            state.subadmins.discard(uid); save()
            bot.reply_to(message, say_stop(f"`{uid}`  𝒓𝒆𝒎𝒐𝒗𝒆𝒅 🌷"), parse_mode="Markdown")
        except ValueError:
            try:
                member = bot.get_chat_member(message.chat.id, target)
                state.subadmins.discard(member.user.id); save()
                bot.reply_to(message, say_stop(f"@{target}  𝒓𝒆𝒎𝒐𝒗𝒆𝒅 🌷"))
            except Exception:
                bot.reply_to(message, say_no(f"𝑪𝒐𝒖𝒍𝒅 𝒏𝒐𝒕 𝒇𝒊𝒏𝒅  '{target}'"))

    def cmd_listsubadmin(message):
        if not admin_only(message): return
        if not state.subadmins:
            bot.reply_to(message, say_info("𝑵𝒐  𝒔𝒖𝒃𝒂𝒅𝒎𝒊𝒏𝒔  𝒚𝒆𝒕 🌸")); return
        body = "\n".join(f"     ✦  `{uid}`" for uid in state.subadmins)
        bot.reply_to(message,
            "\n╭─❀  𝑺 𝑼 𝑩 𝑨 𝑫 𝑴 𝑰 𝑵 𝑺  ❀─╮\n"
            f"{body}\n"
            "╰──────────────────────╯\n",
            parse_mode="Markdown")

    # ── catch-all : auto-delete + auto-react ──────────────────
    def cmd_any(message):
        chat_id = message.chat.id
        user_id = message.from_user.id if message.from_user else None
        if user_id and chat_id in state.auto_delete and user_id in state.auto_delete[chat_id]:
            try: bot.delete_message(chat_id, message.message_id)
            except Exception: pass
            return
        emoji = state.auto_react.get(chat_id)
        if emoji:
            try:
                bot.set_message_reaction(
                    chat_id, message.message_id,
                    [telebot.types.ReactionTypeEmoji(emoji)]
                )
            except Exception: pass

    # ═════════════════════════════════════════════════════════
    #  📌  Register — every command with / AND prefix-less
    # ═════════════════════════════════════════════════════════
    reg(["start", "menu", "help"],      cmd_start)
    reg(["ping"],                       cmd_ping)
    reg(["id"],                         cmd_id)
    reg(["uptime"],                     cmd_uptime)
    reg(["stats"],                      cmd_stats)
    reg(["broadcast"],                  cmd_broadcast)
    reg(["givemeadmin", "give_me_admin"], cmd_givemeadmin)
    bot.message_handler(
        func=lambda m: bool(m.text and m.text.strip().lstrip("/").lower() == "give me admin")
    )(cmd_givemeadmin)
    reg(["spam"],                       cmd_spam)
    reg(["spamoff"],                    cmd_spamoff)
    reg(["nc"],                         cmd_nc)
    reg(["ncoff"],                      cmd_ncoff)
    reg(["dc"],                         cmd_dc)
    reg(["dcoff"],                      cmd_dcoff)
    reg(["auto_delete", "autodelete"],  cmd_auto_delete)
    reg(["status"],                     cmd_status)
    reg(["react"],                      cmd_react)
    reg(["stopreact"],                  cmd_stopreact)
    reg(["addsubadmin"],                cmd_addsubadmin)
    reg(["removesubadmin"],             cmd_removesubadmin)
    reg(["listsubadmin"],               cmd_listsubadmin)

    # catch-all MUST be last
    bot.message_handler(
        func=lambda m: True,
        content_types=["text","photo","sticker","video","audio","document",
                       "voice","animation","video_note","poll"],
    )(cmd_any)

# ═══════════════════════════════════════════════════════════════
#  🚀  BOT LAUNCHER
# ═══════════════════════════════════════════════════════════════
def start_bot(token: str, label: str):
    logger.info(f"[{label}]  𝑐ℎ𝑒𝑐𝑘𝑖𝑛𝑔  𝑐𝑟𝑒𝑑𝑒𝑛𝑡𝑖𝑎𝑙𝑠 …")
    bot = telebot.TeleBot(token, parse_mode=None)

    try:
        me = bot.get_me()
        _bot_me_ids[label] = me.id
        logger.info(f"[{label}]  ✅  𝑐𝑜𝑛𝑛𝑒𝑐𝑡𝑒𝑑  𝑎𝑠  @{me.username}")
    except telebot.apihelper.ApiTelegramException as e:
        logger.error(f"[{label}]  ❌  𝑖𝑛𝑣𝑎𝑙𝑖𝑑  𝑜𝑟  𝑟𝑒𝑣𝑜𝑘𝑒𝑑  𝑡𝑜𝑘𝑒𝑛  ➜  {e}")
        return
    except Exception as e:
        logger.error(f"[{label}]  ❌  𝑐𝑜𝑢𝑙𝑑  𝑛𝑜𝑡  𝑐𝑜𝑛𝑛𝑒𝑐𝑡  ➜  {e}")
        return

    _bot_start_times[label] = time.time()

    state = BotState()
    _all_states[label] = state
    register_handlers(bot, state, label)
    resume_state(label, state, bot)

    while True:
        try:
            bot.infinity_polling(
                timeout=20,
                long_polling_timeout=15,
                skip_pending=True,
            )
            break
        except Exception as e:
            logger.warning(f"[{label}]  ⚠️  𝑝𝑜𝑙𝑙𝑖𝑛𝑔  𝑒𝑟𝑟𝑜𝑟  ➜  {e}  ·  𝑟𝑒𝑡𝑟𝑦  𝑖𝑛  10𝑠")
            time.sleep(10)

# ═══════════════════════════════════════════════════════════════
#  🎀  ENTRY POINT
# ═══════════════════════════════════════════════════════════════
def startup_banner() -> str:
    return (
        "\n"
        "   ╭──────────────────────────────────────────────╮\n"
        "   │      ✨   𝑺 𝑰 𝑫   𝑩 𝑶 𝑻   ✨               │\n"
        "   │      ❝  𝑴 𝑼 𝑳 𝑻 𝑰 - 𝑩 𝑶 𝑻  ❞              │\n"
        "   │      𝒈𝒊𝒓𝒍𝒚  𝒂𝒔𝒔𝒊𝒔𝒕𝒂𝒏𝒕  𝒆𝒅𝒊𝒕𝒊𝒐𝒏              │\n"
        "   ╰──────────────────────────────────────────────╯\n"
    )

if __name__ == "__main__":
    print(startup_banner())
    print(f"   🌸  𝑶𝒘𝒏𝒆𝒓     :  {OWNER_NAME}")
    print(f"   🆔  𝑶𝒘𝒏𝒆𝒓 𝑰𝑫𝒔  :  {', '.join(str(x) for x in OWNER_IDS)}")
    print(f"   🤖  𝑰𝒏𝒔𝒕𝒂𝒏𝒄𝒆𝒔  :  {len(BOT_TOKENS)}")
    print(f"   💾  𝑺𝒕𝒂𝒕𝒆     :  {STATE_FILE}")
    print(f"   ⚡  𝑷𝒓𝒆𝒇𝒊𝒙𝒍𝒆𝒔𝒔 :  {'𝑶𝑵' if PREFIXLESS_COMMANDS else '𝑶𝑭𝑭'}")
    print(f"   {'━' * 46}\n")

    for idx, token in enumerate(BOT_TOKENS, start=1):
        t = threading.Thread(target=start_bot, args=(token, f"Bot{idx}"), daemon=True)
        t.start()
        time.sleep(0.5)

    print("\n   ✨  𝑺𝒕𝒂𝒓𝒕𝒖𝒑  𝒔𝒆𝒒𝒖𝒆𝒏𝒄𝒆  𝒊𝒏𝒊𝒕𝒊𝒂𝒕𝒆𝒅  ·  𝒄𝒉𝒆𝒄𝒌  𝒍𝒐𝒈𝒔  𝒂𝒃𝒐𝒗𝒆  ✨\n")
    try:
        while True:
            time.sleep(60)
    except KeyboardInterrupt:
        save_all_states()
        print(f"\n   🌸  𝑮 𝒐 𝒐 𝒅 𝒃 𝒚 𝒆 ~   —  {OWNER_NAME}  ✨\n")
