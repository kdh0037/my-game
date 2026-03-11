import streamlit as st
import pandas as pd
import google.generativeai as genai
import json
import os
import random
import time
from datetime import datetime

# =========================
# 1. Gemini API 설정 (수정됨)
# =========================
# 직접 키를 적지 않고, Streamlit의 비밀 금고(Secrets)에서 가져옵니다.
if "GEMINI_API_KEY" in st.secrets:
    GENAI_API_KEY = st.secrets["GEMINI_API_KEY"]
else:
    # 만약 금고에 없다면 코드에 적힌 걸 쓰지만, 보안상 위험하니 금고를 쓰는 게 좋아요!
    GENAI_API_KEY = "아까_복사하신_실제_API키" 

genai.configure(api_key=GENAI_API_KEY)

@st.cache_resource
def load_ai():
    try:
        # 모델 이름도 최신 버전인 'gemini-1.5-flash'로 쓰는 게 더 안정적입니다!
        model = genai.GenerativeModel("gemini-1.5-flash")
        return model
    except Exception as e: 
        return str(e)

model_result = load_ai()

# =========================
# 2. 데이터 관리 및 시스템 정의
# =========================
DB_FILE = "player_data.csv"

# 등급별 보너스 및 연출 설정
GRADE_BONUS = {
    "일반": {"dmg": 0, "exp": 0, "color": "gray", "effect": "평범한 장비입니다."},
    "희귀": {"dmg": 10, "exp": 5, "color": "blue", "effect": "추가 데미지 +10, 경험치 +5"},
    "영웅": {"dmg": 30, "exp": 15, "color": "purple", "effect": "추가 데미지 +30, 경험치 +15"},
    "전설": {"dmg": 100, "exp": 50, "color": "gold", "effect": "추가 데미지 +100, 경험치 +50, 모든 콤보 활성화"}
}

# 콤보 정보
COMBO_INFO = {
    "🔥 화염 연계": "키워드: 공부, 학습, 독서 (DMG +10)",
    "⚡ 전광 석화": "키워드: 운동, 청소, 정리 (DMG +10)",
    "🛡️ 철벽 방어": "키워드: 휴식, 명상, 수면 (DMG +10)"
}

def init_db():
    default_data = {
        "level": 1, "exp": 0, "boss_hp": 1000,
        "weapon": "[일반] 녹슨 검", "armor": "[일반] 천 갑옷",
        "inventory": json.dumps(["[일반] 녹슨 검", "[일반] 천 갑옷"]),
        "chat_log": json.dumps([{"role": "assistant", "content": "전설의 시작에 오신 것을 환영합니다."}]),
        "sp": 0, 
        "skills": json.dumps({"power": 0, "wisdom": 0, "luck": 0}),
        "daily_quests": json.dumps([{"task": "", "done": False} for _ in range(3)]),
        "last_login": datetime.now().strftime("%Y-%m-%d")
    }
    if not os.path.exists(DB_FILE):
        pd.DataFrame([default_data]).to_csv(DB_FILE, index=False, encoding="utf-8-sig")
    else:
        df = pd.read_csv(DB_FILE, encoding="utf-8-sig")
        for key, val in default_data.items():
            if key not in df.columns: df[key] = val
        # 날짜 체크 후 퀘스트 초기화
        current_date = datetime.now().strftime("%Y-%m-%d")
        if str(df.iloc[0]["last_login"]) != current_date:
            df.at[0, "daily_quests"] = default_data["daily_quests"]
            df.at[0, "last_login"] = current_date
        df.to_csv(DB_FILE, index=False, encoding="utf-8-sig")

def load_data():
    init_db()
    df = pd.read_csv(DB_FILE, encoding="utf-8-sig")
    data = df.iloc[0].to_dict()
    for key in ["inventory", "chat_log", "skills", "daily_quests"]:
        if isinstance(data[key], str): data[key] = json.loads(data[key])
    return data

def save_data(data):
    d = data.copy()
    for key in ["inventory", "chat_log", "skills", "daily_quests"]:
        d[key] = json.dumps(d[key], ensure_ascii=False)
    pd.DataFrame([d]).to_csv(DB_FILE, index=False, encoding="utf-8-sig")

def get_grade(item_name):
    return item_name.split("]")[0].replace("[", "") if "]" in item_name else "일반"

# =========================
# 3. UI 구성
# =========================
st.set_page_config(page_title="Legend of Quest", layout="wide")
player = load_data()

# 세트 보너스 계산
w_grade = get_grade(player["weapon"])
a_grade = get_grade(player["armor"])
set_dmg = 0
set_msg = ""
if w_grade == a_grade and w_grade != "일반":
    if w_grade == "전설": set_dmg = 50; set_msg = "🔱 [전설 세트] 신의 권능 (DMG +50)"
    elif w_grade == "영웅": set_dmg = 20; set_msg = "🔮 [영웅 세트] 영웅의 기개 (DMG +20)"
    elif w_grade == "희귀": set_dmg = 5; set_msg = "💎 [희귀 세트] 숙련자의 조화 (DMG +5)"

st.title("🐉 Legend of Quest")

tab1, tab2, tab3, tab4, tab5 = st.tabs(["⚔️ 전투", "🎯 일일 퀘스트", "📜 상태창", "🌳 스킬트리", "🎒 가방"])

# --- [탭 1] 전투 ---
with tab1:
    hp = int(player["boss_hp"])
    st.progress(max(0, hp) / 1000, text=f"BOSS HP : {hp}/1000")
    if set_msg: st.toast(set_msg)
    
    for msg in player["chat_log"]:
        with st.chat_message(msg["role"]): st.markdown(msg["content"])
    
    if task := st.chat_input("오늘의 성과를 보고하여 드래곤을 공격하세요!"):
        player["chat_log"].append({"role": "user", "content": task})
        
        # 데미지 계산 (기본 + 근력 + 장비 + 세트 + 콤보)
        combo_bonus = 10 if any(w in task for w in ["공부", "운동", "독서", "정리", "휴식"]) else 0
        equip_dmg = GRADE_BONUS[w_grade]["dmg"] + GRADE_BONUS[a_grade]["dmg"]
        total_dmg = 20 + (player["skills"]["power"] * 5) + equip_dmg + set_dmg + combo_bonus
        
        # 경험치 계산 (기본 + 지혜 + 장비보너스)
        equip_exp = GRADE_BONUS[w_grade]["exp"] + GRADE_BONUS[a_grade]["exp"]
        total_exp = 10 + (player["skills"]["wisdom"] * 2) + equip_exp
        
        prompt = f"RPG 마스터. {task}를 판타지 전투로 묘사. DMG:{total_dmg}. JSON: {{'story':'...'}}"
        try:
            res = model_result.generate_content(prompt, generation_config={"response_mime_type": "application/json"})
            story = json.loads(res.text)['story']
            
            player["boss_hp"] -= total_dmg
            player["exp"] += total_exp
            if player["exp"] >= 100:
                player["level"] += 1; player["exp"] = 0; player["sp"] += 1
            
            # 아이템 드랍 로직 (캡 70%)
            drop_chance = min(0.3 + (player["skills"]["luck"] * 0.05), 0.7)
            item_log = ""
            if random.random() < drop_chance:
                # 등급 결정
                luck = player["skills"]["luck"]
                g_rand = random.random()
                new_grade = "일반"
                if g_rand < 0.01 + (luck*0.005): new_grade = "전설"
                elif g_rand < 0.05 + (luck*0.01): new_grade = "영웅"
                elif g_rand < 0.25 + (luck*0.02): new_grade = "희귀"
                
                new_item = f"[{new_grade}] " + random.choice(["명검", "갑옷", "궁극의 지팡이", "드래곤 스케일"])
                if new_item not in player["inventory"]:
                    player["inventory"].append(new_item)
                    item_log = f"\n\n🎁 **획득:** {new_item}"
                    if new_grade == "전설": st.balloons()
                    elif new_grade == "영웅": st.snow()

            player["chat_log"].append({"role": "assistant", "content": f"{story}\n\n⚔️ **{total_dmg} 데미지!**{item_log}"})
            save_data(player); st.rerun()
        except: st.error("AI 연결 실패")

# --- [탭 2] 일일 퀘스트 ---
with tab2:
    st.header("🎯 오늘의 목표")
    for i in range(3):
        c1, c2 = st.columns([4, 1])
        with c1: player["daily_quests"][i]["task"] = st.text_input(f"목표 {i+1}", value=player["daily_quests"][i]["task"], key=f"q{i}")
        with c2:
            done = st.checkbox("완료", value=player["daily_quests"][i]["done"], key=f"c{i}")
            if done and not player["daily_quests"][i]["done"]:
                player["daily_quests"][i]["done"] = True
                player["exp"] += 30
                if player["exp"] >= 100: player["level"] += 1; player["exp"] = 0; player["sp"] += 1
                save_data(player); st.success("보상 획득! (EXP +30)"); st.rerun()
    if st.button("💾 목표 저장"): save_data(player); st.success("저장됨")

# --- [탭 3] 상태창 ---
with tab3:
    st.header("📜 모험가 정보")
    col1, col2 = st.columns(2)
    with col1:
        st.metric("레벨", f"Lv.{player['level']}")
        st.write(f"경험치: {player['exp']}/100")
        st.progress(player['exp']/100)
    with col2:
        st.write(f"🗡️ 무기: :{GRADE_BONUS[w_grade]['color']}[{player['weapon']}]")
        st.write(f"🛡️ 방어구: :{GRADE_BONUS[a_grade]['color']}[{player['armor']}]")
        if set_msg: st.success(set_msg)
    st.divider()
    st.subheader("⚡ 콤보 가이드")
    for k, v in COMBO_INFO.items(): st.write(f"**{k}**: {v}")

# --- [탭 4] 스킬트리 ---
with tab4:
    st.header("🌳 스킬 포인트: " + str(player["sp"]))
    c1, c2, c3 = st.columns(3)
    skills = ["power", "wisdom", "luck"]
    names = ["💪 근력 (공격력+5)", "📚 지혜 (전투EXP+2)", "🍀 행운 (드랍률+5%)"]
    for i, s in enumerate(skills):
        with [c1, c2, c3][i]:
            st.write(f"**{names[i]}**")
            st.write(f"Lv. {player['skills'][s]}")
            if st.button(f"강화 (-1 SP)", key=s, disabled=player["sp"]<1):
                player["skills"][s] += 1; player["sp"] -= 1; save_data(player); st.rerun()

# --- [탭 5] 가방 ---
with tab5:
    st.header("🎒 소지품")
    for item in player["inventory"]:
        ig = get_grade(item)
        st.write(f"- :{GRADE_BONUS[ig]['color']}[{item}]")
        if st.button(f"장착하기", key="eq_"+item):
            if "갑옷" in item or "스케일" in item: player["armor"] = item
            else: player["weapon"] = item

            save_data(player); st.rerun()
