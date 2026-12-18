# 统一 quality 门禁迁移记录

## A · 从 dev f5b1033 进入并行验收

仅修改 PR 验收。保留原 pr-checks.yml 及必需绑定，按目标分支运行 quality。dev 对应单元与组件，main 仅接受同仓 dev 的普通合并，执行契约与集成。禁止用分支推送、标签或手工运行替代。按实际基线、源提交、候选树、Actions 应用 15368 和实际测试步骤验收。

本地独立工作树的临时目录父级缺失导致首轮未进入用例。创建父目录后，门禁、裁剪、历史过渡和原发布契约共 96 项通过，Ruff 检查、格式及改动范围 Pyright 通过。未运行第四层。

## B/C · 切换约束

规则 JSON 仅描述目标状态。逐分支等待新旧检查实际成功后增绑 quality，读回确认双绑定与合并条件后撤销旧绑定。两个分支均切换后才下线重复 PR 触发。若出现异常，先恢复可用的旧工作流及其绑定，再移除异常绑定。保持最新基线、强制 PR、禁止强推和删除，无绕过。

发布工作流、审批环境和既有发行物不在本次变更范围内。旧发布资格核验依赖原工作流与证据格式，单门禁候选不得推定具备正式发布资格，后续需独立验证发布和匿名核验兼容性。合并队列未启用，启用前须另行适配。

## A/B 远端实测 · 2026-12-18

| PR | 原检查运行 | quality 运行 | 实际用例 | 合入提交 |
| --- | --- | --- | --- | --- |
| [#58](https://github.com/tsyecommercialdesigner-cloud/zhenzhen-seedancevideo-mcp/pull/58) → dev | [dev-unit-component](https://github.com/tsyecommercialdesigner-cloud/zhenzhen-seedancevideo-mcp/actions/runs/50238680318) | [quality](https://github.com/tsyecommercialdesigner-cloud/zhenzhen-seedancevideo-mcp/actions/runs/50238680373) | 713 单元、组件 | 392577c1ee1745eb8f3c879368c9f36d4cee06e6 |
| [#59](https://github.com/tsyecommercialdesigner-cloud/zhenzhen-seedancevideo-mcp/pull/59) → main | [main-contract-integration](https://github.com/tsyecommercialdesigner-cloud/zhenzhen-seedancevideo-mcp/actions/runs/50238992874) | [quality](https://github.com/tsyecommercialdesigner-cloud/zhenzhen-seedancevideo-mcp/actions/runs/50238992816) | 377 契约、集成 | aef57e74e9da154768377dec2405fbb41f08866e |

新旧均成功。两轮核对 PR 源、基线、实际合并父链和文件树，候选与结果同树 1388084303c30f5606a5c3a7daa82a6e35fd5993。分别对 dev 29795011、main 29681703 先增绑，读回双检查及 CLEAN 后撤销旧绑定，保留全部基础保护，main 限普通合并。无新标签、发布或故障注入。

## C 单门禁验收准备

将原工作流原样移至 scripts/ci_branch_legacy.yml 供历史测试与回退。新测试断言仅 ci.yml 处理 PR。本地 205 项隔离测试、全仓 Ruff、格式、Pyright、手册检查通过。最终 PR、运行和清理结果在合入后另记，避免提前声称成功。
