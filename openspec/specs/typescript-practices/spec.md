# typescript-practices Specification

## Purpose

为集成项目中实际存在的 TypeScript 代码定义统一且可验证的风格与类型约束，区分语言约定、框架选择及运行通道，避免将某个框架或编码助手的行为推广为所有项目要求。

详细说明见 [guide.md](guide.md)。

## Requirements

### Requirement: 适用范围与命名
项目 SHALL 只对 TypeScript 代码应用本分类，采用指南中的文件、标识符及测试命名默认值，格式入口和既有框架例外明确记录。

#### Scenario: 适用范围与命名验收
- **WHEN** 项目无 TypeScript 或框架要求固定名称
- **THEN** 标为不适用或保留有依据的名称，不增加无关工具链。

### Requirement: 函数与文档
项目 SHALL 保持单一职责，按指南控制函数长度与参数数量，对外方法提供 JSDoc，注释解释原因。

#### Scenario: 函数与文档验收
- **WHEN** 函数超过默认预算或错误被捕获
- **THEN** 拆分或说明例外；不得空 catch 吞错或保留失效注释代码。

### Requirement: 类型与配置
项目 SHALL 校验 unknown 输入，禁止 any 逃避类型约束；按真实语义定义可选属性和枚举，隔离秘密及环境配置。

#### Scenario: 类型与配置验收
- **WHEN** 外部数据或配置进入接口
- **THEN** 收窄并验证类型，保留缺失与 undefined 的语义差异，不泄露或硬编码凭据。

### Requirement: 日志错误与验证
项目 SHALL 按运行边界使用日志和错误契约，对生成与人工代码执行相同实际检查。

#### Scenario: 日志错误与验证验收
- **WHEN** 项目并非 NestJS 或只完成 AI 审阅
- **THEN** 不强加 NestJS 依赖，不以助手指令代替 lint、类型检查、测试和契约验证。

### Requirement: Node.js 工具链安装验收

使用 Node.js 工具链的项目 SHALL 按[Node.js 工具链安装验收](guide.md#nodejs-工具链安装验收)在[第三层集成测试](../engineering-practices/spec.md#requirement-四级-ci-固定触发边界)中实际安装并核验 Node.js、配套 npm 和项目包管理器，冻结安装依赖并验证交付入口。Windows 默认经 NVM for Windows 安装和选版。

#### Scenario: 项目目录改变实际工具版本
- **WHEN** 切换 Node.js 或进入项目目录后，同名入口、全局前缀或项目配置可能改变命令解析
- **THEN** 复核实际进程及包管理器来源和版本。发现预装工具替代、未经批准的版本切换或锁文件不匹配时停止。纯 JavaScript 项目验证运行行为，无需增加 TypeScript 编译步骤。

### Requirement: 包管理与严格类型检查
项目 SHALL 默认使用 pnpm 并固定版本、提交 pnpm-lock.yaml，通过冻结锁文件安装；启用 TypeScript strict 并将实际类型检查纳入 CI。已有 npm 等项目可保留有依据的兼容路径。

#### Scenario: 新项目与既有项目
- **WHEN** 选择包管理器或调整类型配置
- **THEN** 分别验证依赖复现与类型检查，不能认为 pnpm 自动增强类型；记录既有工具链例外且不静默迁移锁文件。

### Requirement: TypeScript 组件的条件适用与交付验证

项目 SHALL 仅对实际使用 Node.js 或 TypeScript 的组件执行其语言专属要求。按组件所属维护路径和实际风险选择验证范围，保留已有的工具链及严格类型检查约束。

#### Scenario: 当前服务仅交付 Python
- **WHEN** 只同步 TypeScript 工程规范，项目没有对应交付或构建组件
- **THEN** 标明语言专属安装与运行验证不适用，不引入 Node.js、pnpm、锁文件或额外 CI 作业，不记录为已通过 Node.js 验收。

#### Scenario: 后续引入承担维护职责的 Node.js 组件
- **WHEN** 组件参与安装、升级、核验或恢复
- **THEN** CI 精确固定 Node.js、包管理器和依赖锁，核对 Windows 实际入口、工具来源及受信运行条件。成员端先检查兼容范围与能力，必要时在授权内隔离准备，不隐式切换全局版本。涉及共享任务状态时遵守 L3、子进程 GitHub API 零调用和原版本离线恢复要求，按影响验证拒绝及中断路径。
