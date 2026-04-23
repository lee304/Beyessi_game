"""Insert demo data via API."""
import requests

BASE = "http://localhost:5000/api"

caps = [
    {
        "name": "重火力打击编组",
        "description": "以远程精确打击为核心的重火力作战编组",
        "kill_chain": {
            "discover": ["雷达扫描", "卫星侦察", "T18无人机"],
            "locate": ["三角定位", "信号源定位", "光电定位"],
            "track": ["连续跟踪", "间歇跟踪"],
            "aim": ["精确瞄准", "区域瞄准"],
            "engage_attack": ["精确打击", "火力覆盖", "巡飞弹攻击"],
            "engage_defend": ["电子干扰", "机动规避"],
            "assess": ["毁伤评估", "二次侦察"],
        },
    },
    {
        "name": "电子战压制编组",
        "description": "以电磁压制和信息对抗为核心的电子战编组",
        "kill_chain": {
            "discover": ["电子侦察", "无源探测"],
            "locate": ["测向交叉定位", "频谱分析定位"],
            "track": ["电磁特征跟踪", "网络追踪"],
            "aim": ["波束指向", "频率锁定"],
            "engage_attack": ["电磁压制", "网络攻击"],
            "engage_defend": ["频率跳变", "功率管控"],
            "assess": ["效果评估", "电磁态势感知"],
        },
    },
    {
        "name": "隐蔽渗透编组",
        "description": "以特种作战和隐蔽渗透为核心的小规模精确行动",
        "kill_chain": {
            "discover": ["人力情报", "微型无人机"],
            "locate": ["GPS标记", "激光测距"],
            "track": ["目视跟踪", "声学追踪"],
            "aim": ["激光指引", "坐标瞄准"],
            "engage_attack": ["狙击手打击", "定点爆破"],
            "engage_defend": ["烟雾遮蔽", "伪装隐蔽"],
            "assess": ["现场确认", "远程监视"],
        },
    },
    {
        "name": "无人机集群编组",
        "description": "无人机蜂群协同作战，覆盖侦察打击评估全链路",
        "kill_chain": {
            "discover": ["无人机蜂群侦察", "SAR成像", "红外探测"],
            "locate": ["多源数据融合定位", "协同三角定位"],
            "track": ["接力跟踪", "蜂群协同跟踪"],
            "aim": ["自主目标分配", "协同瞄准"],
            "engage_attack": ["蜂群饱和攻击", "自杀式无人机"],
            "engage_defend": ["编队机动", "诱饵无人机"],
            "assess": ["实时视频评估", "多角度确认"],
        },
    },
    {
        "name": "综合防空编组",
        "description": "多层防空体系，覆盖远中近三层拦截",
        "kill_chain": {
            "discover": ["预警雷达", "红外搜索", "光电监视"],
            "locate": ["火控雷达锁定", "多传感器融合"],
            "track": ["连续跟踪", "电磁特征跟踪"],
            "aim": ["精确瞄准", "波束指向"],
            "engage_attack": ["远程防空导弹", "近程防空炮"],
            "engage_defend": ["电子干扰", "烟雾遮蔽"],
            "assess": ["毁伤评估", "效果评估"],
        },
    },
]

tactics = [
    {
        "name": "发现环节战法库v1", "phase": "discover",
        "red_tactics": ["雷达扫描", "卫星侦察", "T18无人机", "电子侦察", "人力情报"],
        "blue_tactics": ["电磁静默", "充气假目标", "烟雾遮蔽", "地下隐蔽", "电子欺骗"],
        "matrix": [[0.85,0.63,0.72,0.45,0.58],[0.78,0.55,0.68,0.52,0.61],[0.92,0.63,0.45,0.38,0.55],[0.65,0.72,0.80,0.60,0.35],[0.42,0.85,0.75,0.70,0.88]],
    },
    {
        "name": "定位环节战法库v1", "phase": "locate",
        "red_tactics": ["三角定位", "信号源定位", "光电定位", "测向交叉定位"],
        "blue_tactics": ["频率跳变", "多点诱骗", "反射干扰", "位置欺骗"],
        "matrix": [[0.80,0.55,0.62,0.48],[0.72,0.68,0.58,0.42],[0.85,0.50,0.70,0.55],[0.68,0.75,0.45,0.60]],
    },
    {
        "name": "跟踪环节战法库v1", "phase": "track",
        "red_tactics": ["连续跟踪", "间歇跟踪", "电磁特征跟踪"],
        "blue_tactics": ["机动规避", "释放诱饵", "电磁沉默"],
        "matrix": [[0.75,0.60,0.82],[0.58,0.72,0.65],[0.70,0.55,0.45]],
    },
    {
        "name": "瞄准环节战法库v1", "phase": "aim",
        "red_tactics": ["精确瞄准", "区域瞄准", "波束指向"],
        "blue_tactics": ["高速机动", "电子对抗", "隐身技术"],
        "matrix": [[0.88,0.52,0.45],[0.65,0.70,0.60],[0.72,0.40,0.55]],
    },
    {
        "name": "交战(攻)环节战法库v1", "phase": "engage_attack",
        "red_tactics": ["精确打击", "火力覆盖", "巡飞弹攻击", "电磁压制"],
        "blue_tactics": ["硬防护", "软杀伤对抗", "机动闪避", "反击"],
        "matrix": [[0.82,0.55,0.48,0.35],[0.70,0.78,0.62,0.45],[0.75,0.60,0.52,0.40],[0.45,0.65,0.70,0.58]],
    },
    {
        "name": "交战(防)环节战法库v1", "phase": "engage_defend",
        "red_tactics": ["电子干扰", "机动规避", "烟雾遮蔽", "伪装隐蔽"],
        "blue_tactics": ["精确打击", "区域覆盖", "跟踪制导", "饱和攻击"],
        "matrix": [[0.72,0.55,0.68,0.42],[0.65,0.48,0.58,0.38],[0.60,0.70,0.45,0.52],[0.78,0.62,0.72,0.35]],
    },
    {
        "name": "评估环节战法库v1", "phase": "assess",
        "red_tactics": ["毁伤评估", "二次侦察", "效果评估"],
        "blue_tactics": ["伪装损毁", "信息欺骗", "快速修复"],
        "matrix": [[0.80,0.55,0.62],[0.72,0.48,0.70],[0.68,0.60,0.58]],
    },
]

cpts = [
    {"name":"发现->定位 CPT","from_phase":"discover","to_phase":"locate","associations":{"雷达扫描→三角定位":0.85,"雷达扫描→信号源定位":0.60,"卫星侦察→光电定位":0.78,"卫星侦察→三角定位":0.72,"T18无人机→光电定位":0.88,"电子侦察→测向交叉定位":0.82,"电子侦察→信号源定位":0.75,"人力情报→GPS标记":0.90}},
    {"name":"定位->跟踪 CPT","from_phase":"locate","to_phase":"track","associations":{"三角定位→连续跟踪":0.80,"三角定位→间歇跟踪":0.65,"信号源定位→电磁特征跟踪":0.85,"光电定位→连续跟踪":0.78,"测向交叉定位→电磁特征跟踪":0.82}},
    {"name":"跟踪->瞄准 CPT","from_phase":"track","to_phase":"aim","associations":{"连续跟踪→精确瞄准":0.88,"连续跟踪→区域瞄准":0.70,"间歇跟踪→区域瞄准":0.75,"间歇跟踪→精确瞄准":0.55,"电磁特征跟踪→波束指向":0.82}},
    {"name":"瞄准->交战(攻) CPT","from_phase":"aim","to_phase":"engage_attack","associations":{"精确瞄准→精确打击":0.90,"精确瞄准→巡飞弹攻击":0.78,"区域瞄准→火力覆盖":0.85,"波束指向→电磁压制":0.88}},
    {"name":"瞄准->交战(防) CPT","from_phase":"aim","to_phase":"engage_defend","associations":{"精确瞄准→电子干扰":0.72,"区域瞄准→烟雾遮蔽":0.68,"波束指向→电子干扰":0.80}},
    {"name":"交战(攻)->评估 CPT","from_phase":"engage_attack","to_phase":"assess","associations":{"精确打击→毁伤评估":0.92,"火力覆盖→毁伤评估":0.80,"巡飞弹攻击→二次侦察":0.85,"电磁压制→效果评估":0.78}},
    {"name":"交战(防)->评估 CPT","from_phase":"engage_defend","to_phase":"assess","associations":{"电子干扰→效果评估":0.75,"机动规避→二次侦察":0.70,"烟雾遮蔽→毁伤评估":0.65,"伪装隐蔽→效果评估":0.72}},
]

print("=== Writing demo data ===")
for c in caps:
    r = requests.post(f"{BASE}/capabilities", json=c)
    print(f"  Cap: {c['name']} -> {r.status_code}")
for t in tactics:
    r = requests.post(f"{BASE}/tactics", json=t)
    print(f"  Tac: {t['name']} -> {r.status_code}")
for c in cpts:
    r = requests.post(f"{BASE}/cpt", json=c)
    print(f"  CPT: {c['name']} -> {r.status_code}")
print(f"Done: {len(caps)} caps, {len(tactics)} tactics, {len(cpts)} cpts")
