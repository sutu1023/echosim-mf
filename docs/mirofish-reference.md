# 从 MiroFish 源码到 EchoSim 的 12 个 change

武大案例在参考页面以五步呈现。拆分 EchoSim 时，以每步能够独立观察的输入和结果为界。参考仓库固定在 `7657031ac01184afe2cb220f5ee3545573b5e843`，便于答辩时找到同一版代码。[参考 Demo](https://666ghj.github.io/mirofish-demo/) · [五步前端组件](https://github.com/666ghj/MiroFish/tree/7657031ac01184afe2cb220f5ee3545573b5e843/frontend/src/components)

| Demo 步骤 | 源码中的职责 | EchoSim 的对应交付与分界 |
|---|---|---|
| 图谱构建 | 本体生成服务提出实体与关系类型，图谱服务分批送入文本、跟踪构建并读回节点和边。[本体生成](https://github.com/666ghj/MiroFish/blob/7657031ac01184afe2cb220f5ee3545573b5e843/backend/app/services/ontology_generator.py) · [图谱服务](https://github.com/666ghj/MiroFish/blob/7657031ac01184afe2cb220f5ee3545573b5e843/backend/app/services/graph_builder.py) | 04 先保留原文件、物理页、可检索的片段 ID。05 再由模型为图谱节点与边写入这些引用。验收时可分别定位解析错误和抽取错误。 |
| 环境搭建 | 准备模拟时构建平台角色画像与运行配置，可在启动前查看。[准备服务](https://github.com/666ghj/MiroFish/blob/7657031ac01184afe2cb220f5ee3545573b5e843/backend/app/services/simulation_manager.py) · [画像生成](https://github.com/666ghj/MiroFish/blob/7657031ac01184afe2cb220f5ee3545573b5e843/backend/app/services/oasis_profile_generator.py) | 06 固定六类角色。保存含依据、原题、假设公告和轮数的快照，后续运行引用具体快照。 |
| 双平台模拟 | 并行脚本驱动两个平台，运行服务查询动作、时间线与角色统计。[平台脚本](https://github.com/666ghj/MiroFish/tree/7657031ac01184afe2cb220f5ee3545573b5e843/backend/scripts) · [运行服务](https://github.com/666ghj/MiroFish/blob/7657031ac01184afe2cb220f5ee3545573b5e843/backend/app/services/simulation_runner.py) | 07 验证幂等键和 run/job 同一事务。08 用短运行证明转发与回复指向真实前序发言。09 通过中断完整四轮运行，核对恢复后的动作、记忆和历史。 |
| 报告生成 | 报告智能体编排大纲、分节、取证工具、日志与最终报告。[报告智能体](https://github.com/666ghj/MiroFish/blob/7657031ac01184afe2cb220f5ee3545573b5e843/backend/app/services/report_agent.py) · [工具服务](https://github.com/666ghj/MiroFish/blob/7657031ac01184afe2cb220f5ee3545573b5e843/backend/app/services/zep_tools.py) | 10 将版本化研判技能和 MCP 客户端放在同一项。验收员从报告打开原页或本次运行事件，并核对真实工具调用。 |
| 深度互动 | 报告接口可追问分析，模拟接口分别提供单角色、批量访谈和历史记录。[报告接口](https://github.com/666ghj/MiroFish/blob/7657031ac01184afe2cb220f5ee3545573b5e843/backend/app/api/report.py) · [模拟接口](https://github.com/666ghj/MiroFish/blob/7657031ac01184afe2cb220f5ee3545573b5e843/backend/app/api/simulation.py) | 11 复用前一轮已验证的取证和运行上下文，现场输入新问题，检查角色可见性、权限与依赖超时。 |

工程入口另有四项。01 让规约、测试和独立验收有统一入口。02 把构建、持久化、CI 和主干保护落在可启动的骨架上。03 在读取材料前建立用户、会话与项目边界。12 用公网新运行、历史重开、备份恢复和压测验收完整应用。

课程报告的六节分别需要产品说明、AI 参与记录、审核记录、高风险三查、门禁与演示、复盘。独立验收保存规约编号、受测提交、缺陷及复测结果；门禁保存真实失败与修复记录。最终报告和演示录屏可直接引用这些证据。[课程报告模板](https://devops.hello1023.com/课件/第11课-课件-展示与复盘/report-template.html)
