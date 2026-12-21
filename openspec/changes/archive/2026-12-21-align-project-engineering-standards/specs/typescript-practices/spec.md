# Spec Delta

## ADDED Requirements

### Requirement: TypeScript 组件的条件适用与交付验证

项目 SHALL 仅对实际使用 Node.js 或 TypeScript 的组件执行其语言专属要求。按组件所属维护路径和实际风险选择验证范围，保留已有的工具链及严格类型检查约束。

#### Scenario: 当前服务仅交付 Python
- **WHEN** 只同步 TypeScript 工程规范，项目没有对应交付或构建组件
- **THEN** 标明语言专属安装与运行验证不适用，不引入 Node.js、pnpm、锁文件或额外 CI 作业，不记录为已通过 Node.js 验收。

#### Scenario: 后续引入承担维护职责的 Node.js 组件
- **WHEN** 组件参与安装、升级、核验或恢复
- **THEN** CI 精确固定 Node.js、包管理器和依赖锁，核对 Windows 实际入口、工具来源及受信运行条件。成员端先检查兼容范围与能力，必要时在授权内隔离准备，不隐式切换全局版本。涉及共享任务状态时遵守 L3、子进程 GitHub API 零调用和原版本离线恢复要求，按影响验证拒绝及中断路径。
