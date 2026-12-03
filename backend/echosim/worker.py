import argparse
import os
import time
from uuid import uuid4

from .db import database_path, initialize
from .model import ChatModel
from .observability import log_event
from .simulation import work_once


def main():
    parser = argparse.ArgumentParser(description="EchoSim 持久化任务 worker")
    parser.add_argument(
        "--once", action="store_true", help="尝试消费一个决策位置后退出"
    )
    args = parser.parse_args()
    path = database_path()
    initialize(path)
    owner = uuid4().hex
    model = ChatModel()
    log_event("worker.started", worker_id=owner)
    while True:
        processed = work_once(
            path, model, owner, float(os.getenv("ECHOSIM_LEASE_SECONDS", "12"))
        )
        if args.once:
            return
        if not processed:
            time.sleep(0.4)


if __name__ == "__main__":
    main()
