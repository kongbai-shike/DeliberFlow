
from meeting.metrics import decide_status
from meeting.config import MeetingConfig

# 复现 main-v1 price_war delphi 的轨迹
traj = [0.5321, 0.7377, 0.7751, 0.7271, 0.7745]
mov  = [1.0, 0.2, 0.1, 0.1, 0.1]
h = []
for i, (c, m) in enumerate(zip(traj, mov)):
    h.append({"round": i, "consensus": c, "movement": m})
    print(i, decide_status(h, 4, 0.78, 0.06))
print("---- max_rounds=4, 逐步 ----")
h2 = []
for i in range(6):
    h2.append({"round": i, "consensus": 0.5, "movement": 0.5})
    print(i, decide_status(h2, 4, 0.78, 0.06))
