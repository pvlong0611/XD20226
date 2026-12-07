from collections import Counter
import math
import numpy as np
import pandas as pd
import streamlit as st

st.set_page_config(
    page_title="Xóc Đĩa Pro - Dự Đoán (Từ Ván 7)", layout="centered"
)

# --- CSS TÙY CHỈNH GIAO DIỆN TO RÕ CHO DI ĐỘNG ---
st.markdown(
    """
    <style>
    div.stButton > button {
        height: 55px;
        font-size: 18px !important;
        font-weight: bold;
        border-radius: 10px;
        background-color: #f8f9fa;
        border: 2px solid #cbd5e1;
        color: #1e293b;
    }
    div.stButton > button:hover {
        background-color: #ef4444;
        color: white;
        border-color: #ef4444;
    }
    .block-container {
        padding-top: 0.8rem;
        padding-bottom: 2rem;
        padding-left: 0.8rem;
        padding-right: 0.8rem;
    }
    .stAlert {
        padding: 6px 12px !important;
        font-size: 14px !important;
        margin-bottom: 0.5rem !important;
    }
    [data-testid="stMetricValue"] {
        font-size: 32px !important;
        font-weight: 800 !important;
        color: #0f172a !important;
    }
    [data-testid="stMetricDelta"] {
        font-size: 18px !important;
        font-weight: 700 !important;
    }
    </style>
""",
    unsafe_allow_html=True,
)

if "history" not in st.session_state:
  st.session_state.history = []

st.title("🎲 Xóc Đĩa Pro - Dự Đoán (0, 1, 2, 3, 4)")


# --- QUY ĐỔI & TỶ LỆ ĂN CHO VỊ ---
def get_cl_short(val):
  return "C" if val in [0, 2, 4] else "L"


def get_tx2_short(val):
  if val in [0, 1]:
    return "X"
  elif val in [3, 4]:
    return "T"
  return "2"


label_map = {0: "4T", 1: "1Đ3T", 2: "2Đ2T", 3: "3Đ1T", 4: "4Đ"}

# Hệ số ăn thuần theo từng vị (0, 1, 2, 3, 4)
NET_ODDS_VI = {
    "0": 15.0,
    "1": 3.80,
    "2": 2.60,
    "3": 3.80,
    "4": 15.0,
}


# --- PHẦN 1: SIDEBAR CÀI ĐẶT ---
st.sidebar.header("⚙️ Cài Đặt Vốn & Chiến Thuật")
total_capital = st.sidebar.number_input(
    "Tổng Vốn Mang Vào (VNĐ):", min_value=100000, value=5000000, step=100000
)
base_bet = st.sidebar.number_input(
    "Mức Cược Tổng Ban Đầu (VNĐ):", min_value=30000, value=60000, step=10000
)

st.sidebar.markdown("🎯 **Nhóm cửa dự đoán:** `0, 1, 2, 3, 4`")

betting_strategy = st.sidebar.selectbox(
    "Chiến thuật dòng tiền:",
    [
        "Gấp thếp thông minh (Bù lỗ + Sinh lời)",
        "Đều tay (Flat Betting)",
    ],
)

stop_loss_pct = st.sidebar.slider("Cắt Lỗ (%):", 5, 50, 25)
take_profit_pct = st.sidebar.slider("Chốt Lãi (%):", 5, 100, 40)

stop_loss_amount = total_capital * (stop_loss_pct / 100)
take_profit_amount = total_capital * (take_profit_pct / 100)

st.sidebar.markdown("---")
st.sidebar.markdown(f"🛑 **Cắt Lỗ:** -{stop_loss_amount:,.0f}")
st.sidebar.markdown(f"🎯 **Chốt Lãi:** +{take_profit_amount:,.0f}")

if st.sidebar.button("🗑 Reset Lịch Sử"):
  st.session_state.history = []
  st.rerun()

history = st.session_state.history


# --- PHẦN 2: BÀN PHÍM NHẬP LIỆU ---
st.markdown("### ⌨️ Nhập Kết Quả Ván Chơi")
cols_btn = st.columns(6)

for val in range(5):
  with cols_btn[val]:
    if st.button(
        f"{val}\n({label_map[val]})", key=f"btn_{val}", use_container_width=True
    ):
      st.session_state.history.append(val)
      st.rerun()

with cols_btn[5]:
  if st.button("⬅ Xóa", key="btn_back", use_container_width=True):
    if st.session_state.history:
      st.session_state.history.pop()
      st.rerun()


# --- PHẦN 3: BỘ PHÂN TÍCH ĐA CẦU CHO VỊ (0, 1, 2, 3, 4) ---
def _scan_vi_bridges(seq):
  """Quét các dạng cầu trên chuỗi vị (0, 1, 2, 3, 4) và trả về (tên_cầu, vị_dự_báo, điểm)."""
  votes = []
  n = len(seq)
  if n < 3:
    return votes

  # 1. Cầu bệt vị & cảnh báo bệt vị già
  streak_len = 1
  for idx in range(n - 1, 0, -1):
    if seq[idx] == seq[idx - 1]:
      streak_len += 1
    else:
      break

  if streak_len >= 2:
    if streak_len >= 3:
      votes.append(("Bệt vị già -> Đổi", str((int(seq[-1]) + 1) % 5), 1.0))
    else:
      votes.append((f"Bệt vị ({streak_len})", seq[-1], 1.2))

  # 2. Cầu đảo nhịp / luân phiên
  alt_len = 1
  for idx in range(n - 1, 0, -1):
    if seq[idx] != seq[idx - 1]:
      alt_len += 1
    else:
      break
  if alt_len >= 3:
    prev_diff = next(
        (seq[k] for k in range(n - 2, -1, -1) if seq[k] != seq[-1]), None
    )
    if prev_diff:
      votes.append((f"Đảo nhịp ({alt_len})", prev_diff, 1.1))

  # 3. Cầu nhịp 2-1 / 3-1
  if n >= 6:
    if seq[-3] != seq[-1] and seq[-2] == seq[-3]:
      if seq[-4] == seq[-1] and seq[-5] == seq[-1]:
        votes.append(("Cầu nhịp 2-1", seq[-1], 1.4))
  if n >= 5 and seq[-3] != seq[-1] and seq[-2] == seq[-1]:
    votes.append(("Cầu nhịp 2+", seq[-1], 1.15))

  # 4. Bạc nhớ theo độ trễ (lag-1 và lag-2)
  last_s = seq[-1]
  lag1_nexts = [seq[i + 1] for i in range(n - 1) if seq[i] == last_s]
  if lag1_nexts:
    top_l1, cnt_l1 = Counter(lag1_nexts).most_common(1)[0]
    if cnt_l1 >= 2 or len(lag1_nexts) == 1:
      votes.append((f"Bạc nhớ sau {last_s}", top_l1, 1.0 + 0.2 * cnt_l1))

  if n >= 4:
    lag2_anchor = seq[-2]
    lag2_nexts = [seq[i + 2] for i in range(n - 2) if seq[i] == lag2_anchor]
    if lag2_nexts:
      top_l2, cnt_l2 = Counter(lag2_nexts).most_common(1)[0]
      if cnt_l2 >= 2:
        votes.append((f"Bạc nhớ trễ-2 ({lag2_anchor})", top_l2, 1.1))

  # 5. Khớp mẫu N-gram
  for pat_len in (3, 2):
    if n > pat_len:
      pat = tuple(seq[-pat_len:])
      ngram_nexts = [
          seq[i + pat_len]
          for i in range(n - pat_len)
          if tuple(seq[i : i + pat_len]) == pat
      ]
      if ngram_nexts:
        top_ng = Counter(ngram_nexts).most_common(1)[0][0]
        votes.append((f"Khớp mẫu {pat_len}", top_ng, 1.35 * (pat_len / 2)))
        break

  # 6. Biến động nóng/lạnh ngắn hạn
  recent = seq[-8:]
  freq_recent = Counter(recent)
  freq_all = Counter(seq)
  hot_item, hot_cnt = freq_recent.most_common(1)[0]
  if hot_cnt >= 2:
    votes.append((f"Nóng ({hot_cnt}/8)", hot_item, 1.05))

  cold_candidates = [
      k
      for k, all_c in freq_all.items()
      if all_c >= 1 and freq_recent.get(k, 0) == 0
  ]
  if cold_candidates:
    votes.append(("Hồi lạnh", cold_candidates[0], 0.9))

  return votes


def analyze_vi_top3(hist_slice):
  valid_pool = ["0", "1", "2", "3", "4"]
  pos_seq = [str(v) for v in hist_slice]
  raw_votes = _scan_vi_bridges(pos_seq)

  filtered_votes = [
      (name, pred, score)
      for (name, pred, score) in raw_votes
      if pred in valid_pool
  ]

  match_count = Counter()
  score_sum = Counter()
  bridge_reasons = {k: [] for k in valid_pool}

  for name, pred, score in filtered_votes:
    match_count[pred] += 1
    score_sum[pred] += score
    bridge_reasons[pred].append(name)

  base_freq = Counter(pos_seq[-6:])
  ranked = sorted(
      valid_pool,
      key=lambda k: (match_count[k], score_sum[k], base_freq.get(k, 0)),
      reverse=True,
  )

  return ranked[:3], match_count, bridge_reasons


def calculate_bets_vi_exact(target_total_bet, d1, d2, d3, min_profit=10000):
  """
    Phân bổ tiền vào 3 cửa (0-4) theo tỷ lệ nghịch đảo hệ số ăn thuần
    và tự động nâng mức từng cửa lên bội số 10k sao cho trúng bất kỳ cửa nào
    cũng có lãi ròng >= min_profit.
    """
  doors = [d1, d2, d3]
  odds = [NET_ODDS_VI.get(d, 2.6) for d in doors]
  inv = [1.0 / r for r in odds]
  sum_inv = sum(inv)

  bets = [
      max(10000, int(round((target_total_bet * (w / sum_inv)) / 10000.0) * 10000))
      for w in inv
  ]

  for _ in range(10):
    total_b = sum(bets)
    changed = False
    for idx, r in enumerate(odds):
      needed = math.ceil(((total_b + min_profit) / r) / 10000.0) * 10000
      needed = max(10000, int(needed))
      if bets[idx] < needed:
        bets[idx] = needed
        changed = True
    if not changed:
      break

  return bets[0], bets[1], bets[2], sum(bets)


def format_k(amount):
  if amount >= 1000:
    return f"{int(amount // 1000)}k"
  return str(int(amount))


# --- PHẦN 4: CHỈ DỰ ĐOÁN & TÍNH TIỀN TỪ VÁN THỨ 7 TRỞ ĐI (SAU KHI NHẬP ĐỦ 6 VÁN) ---
st.markdown("---")
st.subheader("🤖 Dự Đoán & Tính Tiền (Bắt Đầu Từ Ván 7)")

if len(history) >= 6:
  top3_now, match_cnt_now, reasons_now = analyze_vi_top3(history)
  d1, d2, d3 = top3_now

  simulation_data = []
  running_capital = total_capital
  base_profit_goal = max(10000, int(round((base_bet * 0.25) / 10000.0) * 10000))

  # Chỉ tính thắng thua và lãi lỗ từ ván thứ 7 trở đi (index >= 6)
  for i in range(6, len(history)):
    sub_hist = history[:i]
    sd1, sd2, sd3 = analyze_vi_top3(sub_hist)[0]

    unrecovered_loss = 0.0
    if "Đều tay" not in betting_strategy:
      for item in reversed(simulation_data):
        if "Thua" in item["TT"]:
          val_str = item["Tổng Cược"].replace("k", "000").replace(",", "").strip()
          unrecovered_loss += float(val_str)
        else:
          break

    if "Đều tay" in betting_strategy or unrecovered_loss <= 0:
      current_target = base_bet
      round_min_profit = base_profit_goal
    else:
      round_min_profit = unrecovered_loss + base_profit_goal
      current_target = max(
          base_bet, int(round((unrecovered_loss + base_bet) / 10000.0) * 10000)
      )

    m1, m2, m3, actual_bet = calculate_bets_vi_exact(
        current_target, sd1, sd2, sd3, min_profit=round_min_profit
    )
    actual_pos = str(history[i])

    net_profit = -actual_bet
    if actual_pos == sd1:
      net_profit = (m1 * NET_ODDS_VI[sd1]) - actual_bet
    elif actual_pos == sd2:
      net_profit = (m2 * NET_ODDS_VI[sd2]) - actual_bet
    elif actual_pos == sd3:
      net_profit = (m3 * NET_ODDS_VI[sd3]) - actual_bet

    running_capital += net_profit
    simulation_data.append({
        "Ván": i + 1,
        "Cửa 1": f"{sd1} ({format_k(m1)})",
        "Cửa 2": f"{sd2} ({format_k(m2)})",
        "Cửa 3": f"{sd3} ({format_k(m3)})",
        "Tổng Cược": format_k(actual_bet),
        "KQ": actual_pos,
        "TT": "🟢 Thắng" if net_profit > 0 else "🔴 Thua",
        "Lãi/Lỗ": f"{net_profit:+,.0f}",
        "Ví": f"{running_capital:,.0f}",
    })

  # Tính mức cược cho ván kế tiếp
  unrecovered_loss_next = 0.0
  if "Đều tay" not in betting_strategy:
    for item in reversed(simulation_data):
      if "Thua" in item["TT"]:
        val_str = item["Tổng Cược"].replace("k", "000").replace(",", "").strip()
        unrecovered_loss_next += float(val_str)
      else:
        break

  if "Đều tay" in betting_strategy or unrecovered_loss_next <= 0:
    next_target = base_bet
    next_min_profit = base_profit_goal
  else:
    next_min_profit = unrecovered_loss_next + base_profit_goal
    next_target = max(
        base_bet,
        int(round((unrecovered_loss_next + base_bet) / 10000.0) * 10000),
    )

  money_1, money_2, money_3, total_current_bet = calculate_bets_vi_exact(
      next_target, d1, d2, d3, min_profit=next_min_profit
  )

  col_m1, col_m2, col_m3 = st.columns(3)
  with col_m1:
    st.metric(
        label=f"🥇 Cửa 1 (Trùng {match_cnt_now[d1]} cầu)",
        value=f"{d1}",
        delta=f"Cược: {format_k(money_1)}",
    )
  with col_m2:
    st.metric(
        label=f"🥈 Cửa 2 (Trùng {match_cnt_now[d2]} cầu)",
        value=f"{d2}",
        delta=f"Cược: {format_k(money_2)}",
    )
  with col_m3:
    st.metric(
        label=f"🥉 Cửa 3 (Trùng {match_cnt_now[d3]} cầu)",
        value=f"{d3}",
        delta=f"Cược: {format_k(money_3)}",
    )

  detail_lines = []
  for rank_idx, code in enumerate([d1, d2, d3], start=1):
    c_list = reasons_now.get(code, [])
    c_text = ", ".join(c_list) if c_list else "Tần suất nền"
    detail_lines.append(f"**Cửa {rank_idx} ({code}):** {c_text}")

  st.info(
      f"💰 **Tổng Cược Ván Kế Tiếp:** `{format_k(total_current_bet)}` | "
      + " • ".join(detail_lines)
  )

  st.markdown("---")
  col_w1, col_w2 = st.columns(2)
  with col_w1:
    st.metric(label="💵 Số Dư Ví Thực Tế", value=f"{running_capital:,.0f} VNĐ")
  with col_w2:
    if running_capital <= total_capital - stop_loss_amount:
      st.error("🚨 CHẠM CẮT LỖ!")
    elif running_capital >= total_capital + take_profit_amount:
      st.success("🎯 ĐẠT CHỐT LÃI!")
    else:
      st.info("⚖️ Trạng thái: An toàn")

  if simulation_data:
    st.markdown("### 📊 Lịch Sử Cược & Lãi/Lỗ (Từ Ván 7)")
    df_sim = pd.DataFrame(simulation_data)
    df_sim = df_sim.iloc[::-1].reset_index(drop=True)
    st.dataframe(df_sim, use_container_width=True, hide_index=True)
else:
  st.warning(
      f"⚠️ Đã nhập {len(history)}/6 ván. Hãy nhập đủ 6 ván đầu — từ ván thứ"
      " 7 hệ thống mới bắt đầu dự đoán và tính tiền thắng thua / lãi lỗ!"
  )


# --- PHẦN 5: BẢNG CẦU RÚT GỌN ---
def create_compact_casino_grid(data_list, max_rows=5, max_cols=10):
  if not data_list:
    return pd.DataFrame()
  columns_list, current_col = [], []
  for i, val in enumerate(data_list):
    if i == 0 or val == data_list[i - 1]:
      if len(current_col) < max_rows:
        current_col.append(val)
      else:
        columns_list.append(current_col)
        current_col = [val]
    else:
      columns_list.append(current_col)
      current_col = [val]
  if current_col:
    columns_list.append(current_col)

  num_cols_total = len(columns_list)
  matrix = [["" for _ in range(num_cols_total)] for _ in range(max_rows)]
  for col_idx, col_data in enumerate(columns_list):
    for row_idx, val in enumerate(col_data):
      matrix[row_idx][col_idx] = val

  df_full = pd.DataFrame(matrix)
  df_clipped = (
      df_full.iloc[:, -max_cols:] if num_cols_total > max_cols else df_full
  )
  df_clipped.columns = [f"C{i+1}" for i in range(df_clipped.shape[1])]
  return df_clipped


st.markdown("---")
st.markdown("### 📈 Lịch Sử Cầu Bàn Chơi")
col_b1, col_b2, col_b3 = st.columns(3)

with col_b1:
  st.markdown("**Cầu C / L**")
  cl_data = [get_cl_short(v) for v in history]
  df_cl = create_compact_casino_grid(cl_data)
  st.dataframe(df_cl, use_container_width=True, hide_index=True)

with col_b2:
  st.markdown("**Cầu T / X / 2**")
  tx2_data = [get_tx2_short(v) for v in history]
  df_tx2 = create_compact_casino_grid(tx2_data)
  st.dataframe(df_tx2, use_container_width=True, hide_index=True)

with col_b3:
  st.markdown("**Lịch Sử**")
  chitiet_data = [str(v) for v in history]
  df_ct = create_compact_casino_grid(chitiet_data, max_cols=8)
  st.dataframe(df_ct, use_container_width=True, hide_index=True)