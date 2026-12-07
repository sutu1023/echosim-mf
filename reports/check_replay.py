"""Independently verify an EchoSim /replay response captured from an authorized reader."""

import argparse
import hashlib
import json
import sys
from collections import Counter
from pathlib import Path


MODES = {"full": (40, 4), "quick": (2, 2), "legacy": (4, 2)}
PLATFORMS = ("shortpost", "forum")
ALLOWED_ACTIONS = {"shortpost": {"post", "repost", "comment"}, "forum": {"thread", "reply"}}


def require(condition, explanation):
    if not condition:
        raise ValueError(explanation)


def check_replay(replay, mode, minimum_depth=0):
    rounds, slots = MODES[mode]
    expected = rounds * slots * len(PLATFORMS)
    run, environment, events = replay["run"], replay["environment"], replay["events"]
    require(run["status"] == "completed", "运行尚未完成")
    require(run["environment_id"] == environment["id"], "运行未绑定回放中的快照")
    require(environment["rounds"] == rounds, "快照轮数与验收档位不符")
    require(run["completed_steps"] == run["total_steps"] == len(events) == expected,
            "进度、总数或事件数量与预期不一致")
    roles = {role["id"]: role for role in environment["roles"]}
    require(len(roles) == len(environment["roles"]), "快照存在重复角色 ID")
    seen, depths = {}, {}
    counted, participating = Counter(), set()
    memory_links = 0
    for position, event in enumerate(events, 1):
        key, role = event["id"], event["role_id"]
        require(event["ordinal"] == position and key not in seen, f"序号或事件标识异常 #{position}")
        require(event["run_id"] == run["run_id"] and role in roles, f"事件作用域异常 #{position}")
        require(bool(event["text"].strip()), f"没有发言文本 #{position}")
        require(event["kind"] in ALLOWED_ACTIONS.get(event["platform"], set()),
                f"平台与动作不符 #{position}")
        require(event["source_id"] == roles[role]["source"]["id"] and
                event["category"] == roles[role]["category"], f"角色来源或类别异常 #{position}")
        counted[(event["platform"], event["round"])] += 1
        participating.add(role)
        visible = set(event["visible_ids"])
        for other in visible:
            require(other in seen and seen[other]["platform"] == event["platform"],
                    f"可见集合含未来或其他平台事件 #{position}")
        for other in event["memory_ids"]:
            require(other in seen and seen[other]["role_id"] == role, f"个人记忆越界 #{position}")
            memory_links += 1
        parent = event["parent_id"]
        require((parent is None) == (event["kind"] in {"post", "thread"}),
                f"动作类型与父事件不符 #{position}")
        if parent is not None:
            require(parent in visible and parent in seen, f"父事件不在当时可见集合 #{position}")
        depths[key] = 0 if parent is None else 1 + depths[parent]
        seen[key] = event
    expected_counts = Counter({(p, r): slots for p in PLATFORMS for r in range(1, rounds + 1)})
    require(counted == expected_counts, "平台、轮次或每轮决策数量不一致")
    if mode == "full":
        require(len(roles) == len(participating) == 50, "完整运行未覆盖 50 个不同角色")
        require(len({item["category"] for item in roles.values()}) == 6, "完整运行需覆盖六类群体")
        require(memory_links > 0, "未观察到重复行动角色的已提交记忆")
    max_depth = max(depths.values(), default=0)
    require(max_depth >= minimum_depth, "未观察到期望的多级传播链")
    encoded = json.dumps(events, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()
    return {
        "run": run["run_id"], "environment": environment["id"], "mode": mode,
        "positions": len(events), "platform_round_groups": len(counted),
        "participating_roles": len(participating), "memory_links": memory_links,
        "replies": sum(event["parent_id"] is not None for event in events),
        "maximum_parent_depth": max_depth, "last_ordinal": events[-1]["ordinal"],
        "events_sha256": hashlib.sha256(encoded).hexdigest(),
    }


def main():
    parser = argparse.ArgumentParser(description="校验从已授权运行回放接口取得的 JSON")
    parser.add_argument("replay", type=Path)
    parser.add_argument("--mode", choices=MODES, required=True)
    parser.add_argument("--minimum-depth", type=int, default=0)
    args = parser.parse_args()
    try:
        result = check_replay(json.loads(args.replay.read_text()), args.mode, args.minimum_depth)
    except (OSError, ValueError, KeyError, TypeError) as exc:
        sys.exit(f"回放核验失败：{exc}")
    print(json.dumps(result, ensure_ascii=False, sort_keys=True))


if __name__ == "__main__":
    main()
