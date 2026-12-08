# Proposal

## Why

点选材料节点或边后，读者能看到名称和原始片段，还需要自己从长段材料中找出实体的作用或两者关系。预置案例中，「武汉大学」与「声望悖论」之间有两条边，各自的关系和出处都需要单独辨认。

## What Changes

- 选中实体即可阅读中文信息总结，选中一条材料边即可阅读有方向的关系摘要，并能回到支持该段话的材料物理页和原文。交互参考 MiroFish 在画布中选择对象、阅读详情和关闭详情的方式。[参考 Demo](https://666ghj.github.io/mirofish-demo/) · [参考版本的图谱详情](https://github.com/666ghj/MiroFish/blob/7657031ac01184afe2cb220f5ee3545573b5e843/frontend/src/components/GraphPanel.vue#L50-L176)
- 新构图保存有据的模型摘要。预置案例与已有运行按其固定图谱版本和材料生成可追溯的「材料摘编」，可直接重开。
- 桌面在画布右侧打开详情，手机在当前视口底部打开。用户可用鼠标、触屏、键盘或清单分别选择同一对实体之间的各条关系。

## Capabilities

### New Capabilities

### Modified Capabilities

- `evidence-graph` 增补实体与单条边的摘要、出处及跨版本阅读要求。

## Impact

扩展现有项目图谱和指定版本读取结果中的节点与边，覆盖构图抽取、案例导出、运行快照以及两个入口共用的图谱组件。按图谱原有项目授权读取，沿用原文与 PDF 链接。
