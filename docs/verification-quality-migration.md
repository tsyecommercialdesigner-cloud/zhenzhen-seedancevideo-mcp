# 统一 quality 远端验收 · 2026-12-18

本记录在最后一次合入后本地补记，与 [main 的迁移记录](https://github.com/tsyecommercialdesigner-cloud/zhenzhen-seedancevideo-mcp/blob/ddd368ea7c1b38777dddad4a00ba7484084705fe/docs/quality-migration.md) 配套，未再次触发文档 PR。

| PR | 目标 | 运行（quality 在前） | quality 通过数 | 测试合并候选 | 最终合并提交 | GitHub 规则执行 ID |
| --- | --- | --- | --- | --- | --- | --- |
| [#58](https://github.com/tsyecommercialdesigner-cloud/zhenzhen-seedancevideo-mcp/pull/58) | dev | [50238680373](https://github.com/tsyecommercialdesigner-cloud/zhenzhen-seedancevideo-mcp/actions/runs/50238680373)、[50238680318](https://github.com/tsyecommercialdesigner-cloud/zhenzhen-seedancevideo-mcp/actions/runs/50238680318) | 713 | 561e2e46179d4c981ab886659987f6487188e29e | 392577c1ee1745eb8f3c879368c9f36d4cee06e6 | 5921599795 |
| [#59](https://github.com/tsyecommercialdesigner-cloud/zhenzhen-seedancevideo-mcp/pull/59) | main | [50238992816](https://github.com/tsyecommercialdesigner-cloud/zhenzhen-seedancevideo-mcp/actions/runs/50238992816)、[50238992874](https://github.com/tsyecommercialdesigner-cloud/zhenzhen-seedancevideo-mcp/actions/runs/50238992874) | 377 | 408dee976218056965c9487539d08b8e858ffce8 | aef57e74e9da154768377dec2405fbb41f08866e | 5921734934 |
| [#60](https://github.com/tsyecommercialdesigner-cloud/zhenzhen-seedancevideo-mcp/pull/60) | dev | [50240113250](https://github.com/tsyecommercialdesigner-cloud/zhenzhen-seedancevideo-mcp/actions/runs/50240113250) | 713 | 0044b543b9aa7335fa6118c03926b39e3de8d1c7 | 2336f07e699f40f6c8240fa027b15c3a2be99a1d | 5921766166 |
| [#61](https://github.com/tsyecommercialdesigner-cloud/zhenzhen-seedancevideo-mcp/pull/61) | main | [50240308211](https://github.com/tsyecommercialdesigner-cloud/zhenzhen-seedancevideo-mcp/actions/runs/50240308211) | 377 | b50299bfdb8dd632243b0068d5b86aba02c14f77 | ddd368ea7c1b38777dddad4a00ba7484084705fe | 5921902017 |

四轮均核对基线、源提交、双亲、候选树及最终分支，规则执行均 pass。#58、#59 双检查并行，先增绑再撤旧，候选树 1388084303c30f5606a5c3a7daa82a6e35fd5993。#60、#61 各仅一次 quality，结果同树 eabda943c8e9a901858d444dc01ba5cc57b9abba。dev 等待时 BLOCKED，main 等待时 BEHIND，两者仅有 quality 必需项且通过后 CLEAN。没有主动尝试失败合并，不把 BEHIND 当作单独证明。未测试失败注入或合并队列，未执行回退。

最终有效规则 dev 29795011、main 29681703 均 active，无绕过，要求 PR、最新基线、仅 GitHub Actions 15368 的 quality，禁止强推和删除，main 仅普通合并。两分支仅 ci.yml 与 release.yml，六次均为 PR 事件，合并未触发 push CI。第四层文件对象 ee4d667e47664f753d7f5c4256ece39ce6a809d9 未变，两审批环境保留。未执行发布，旧资格核验依赖已移出的分支工作流，新提交的正式发布及匿名升级仍待适配。

资源清单：.cache/quality-migration 为本次 Agent 专用的 Git 工作树，基于 v0.1.2 后的 dev，含独立 .venv、Ruff 缓存及 .cache/quality-a、quality-c 测试库。A 首轮临时目录缺失，修复目录后 96 项通过。C 205 项通过。合入后检查无工作树变动，git worktree remove 清理，复扫路径不存在，仅原工作树保留。原工作区未发布的第四层模板、其他编辑和本地提交未随本次推送。
