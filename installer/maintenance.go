package main

import (
	"encoding/json"
	"errors"
	"fmt"
	"os"
	"os/exec"
	"path/filepath"
	"strings"
)

var help = errors.New("请核对停机状态、安装目录、维护工具及对应操作记录")

type member struct {
	console
	call func(string, ...string) error
}

func invoke(python string, args ...string) error {
	return invokeObserved(python, "", args...)
}

func invokeObserved(python, observation string, args ...string) error {
	prefix := []string{"-I", "-B", "-m", "seedance_maintenance.cli"}
	if observation != "" {
		identity := "root"
		if args[0] == "package-doctor" {
			identity = "preflight"
		}
		prefix = []string{"-I", "-B", guestObserver, observation, identity, "seedance_maintenance.cli"}
	}
	cmd := exec.Command(python, append(prefix, args...)...)
	cmd.Dir = filepath.Dir(python)
	cmd.Env = safeEnv()
	out, err := cmd.Output()
	if err != nil || !verifiedResult(args[0], out) || !matchesOperation(args, out) {
		if args[0] == "package-resume" {
			return errors.New("续办未通过，请保持停机，核对原操作是否仅可回滚")
		}
		if args[0] == "package-upgrade" {
			return errors.New("升级未通过，请保持停机并检查原清单，勿重复升级")
		}
		return fmt.Errorf("%s 未通过，请检查工具、停机及恢复材料", args[0])
	}
	if observation != "" && args[0] != "package-doctor" {
		fmt.Println("\n" + strings.TrimSpace(string(out)))
	}
	return nil
}

func matchesOperation(args []string, out []byte) bool {
	if args[0] != "package-rollback" && args[0] != "package-resume" {
		return true
	}
	var r struct{ Commit, Backup string }
	if json.Unmarshal(out, &r) != nil {
		return false
	}
	for i, arg := range args {
		if arg == "--manifest" && i+1 < len(args) {
			return matchesBackup(args[i+1], r.Commit, r.Backup, args[0] == "package-rollback")
		}
	}
	return false
}
func matchesBackup(path, sha, id string, rollback bool) bool {
	b, e := small(path)
	var m struct{ Before, After, ID string }
	if e != nil || json.Unmarshal(b, &m) != nil || m.After != commit || m.ID != id || filepath.Base(filepath.Dir(path)) != id || !backupID.MatchString(id) {
		return false
	}
	if rollback {
		return len(m.Before) == 40 && sha == m.Before
	}
	return sha == commit
}
func verifiedResult(mode string, out []byte) bool {
	var r struct {
		Result, Version, Commit, Backup, Action string
		Blockers                                []string
	}
	if json.Unmarshal(out, &r) != nil {
		return false
	}
	switch mode {
	case "package-verify":
		return r.Result == "MATERIALS_OK"
	case "install":
		return r.Result == "INSTALL_OK" && r.Version == version && r.Commit == commit
	case "package-doctor":
		return r.Blockers != nil && len(r.Blockers) == 0 && r.Action == "package-upgrade"
	case "package-upgrade", "package-resume":
		return r.Result == "UPGRADE_OK" && r.Commit == commit && r.Backup != ""
	case "package-rollback":
		return r.Result == "ROLLBACK_OK" && len(r.Commit) == 40 && r.Backup != ""
	}
	return false
}
func safeEnv() []string {
	var env []string
	for _, pair := range os.Environ() {
		k := strings.ToUpper(strings.SplitN(pair, "=", 2)[0])
		if strings.HasPrefix(k, "GIT") || strings.HasPrefix(k, "GH_") || strings.HasPrefix(k, "PYTHON") || strings.HasPrefix(k, "ZHENZHEN_") || strings.HasPrefix(k, "UV_") {
			continue
		}
		env = append(env, pair)
	}
	env = append(env, "GIT_TERMINAL_PROMPT=0", "GIT_CONFIG_COUNT=1", "GIT_CONFIG_KEY_0=credential.helper", "GIT_CONFIG_VALUE_0=")
	return env
}
func toolPath(s selection) string { return filepath.Join(s.work, "recovery") }
func stage(s selection, f files) (string, error) {
	payload, err := toolFiles(f)
	if err != nil {
		return "", err
	}
	dir := toolPath(s)
	if !plain(dir) {
		return "", help
	}
	if !present(dir) {
		if os.MkdirAll(s.work, 0700) != nil {
			return "", help
		}
		temp, e := os.MkdirTemp(s.work, "prepare-")
		if e != nil {
			return "", help
		}
		defer os.RemoveAll(temp)
		for name, b := range payload {
			if create(filepath.Join(temp, name), b) != nil {
				return "", help
			}
		}
		if os.Rename(temp, dir) != nil {
			return "", help
		}
	}
	if verifyDir(dir, payload) != nil {
		return "", invalid
	}
	return filepath.Join(dir, "python.exe"), nil
}
func verifyDir(dir string, payload files) error {
	count := 0
	e := filepath.WalkDir(dir, func(path string, item os.DirEntry, e error) error {
		if e != nil || !plain(path) {
			return invalid
		}
		if item.IsDir() {
			return nil
		}
		n, e := filepath.Rel(dir, path)
		ref, ok := payload[filepath.ToSlash(n)]
		if e != nil || !ok {
			return invalid
		}
		info, e := item.Info()
		if e != nil || info.Size() != int64(len(ref)) {
			return invalid
		}
		b, e := os.ReadFile(path)
		if e != nil || digest(b) != digest(ref) {
			return invalid
		}
		count++
		return nil
	})
	if e != nil || count != len(payload) {
		return invalid
	}
	return nil
}
func materialArgs(path string, f files) []string {
	return []string{"--materials", path, "--tag", "v" + version, "--expected-commit", commit, "--trusted-sha256", digest(f[notice]).Hash}
}
func materialDir(work string, f files) (string, error) {
	dir, e := os.MkdirTemp(work, "verified-")
	if e != nil {
		return "", help
	}
	for _, n := range []string{proofName, notice, sums, runtimeName, bundleName()} {
		if create(filepath.Join(dir, n), f[n]) != nil {
			os.RemoveAll(dir)
			return "", help
		}
	}
	return dir, nil
}
func gitRoute(kind string) bool {
	return kind == "Git 0.1.0" || kind == "Git 0.1.1" || kind == "Git 0.1.2"
}
func (ui console) execute(s selection) error {
	return (member{ui, invoke}).executeWith(s, nil)
}
func (ui member) executeWith(s selection, candidate files) error {
	if s.op == "2" && strings.HasPrefix(s.kind, "Git ") && !gitRoute(s.kind) && s.kind != "Git 0.1.3" {
		return errors.New("该 Git 来源未列入升级矩阵，请保留原版")
	}
	if !validVersion.MatchString(version) || !validHash(proofHash) {
		return invalid
	}
	if s.op == "4" || s.op == "5" {
		return ui.restore(s)
	}
	f, fresh := candidate, false
	if candidate == nil {
		exe, e := self()
		if e != nil {
			return invalid
		}
		f, fresh, e = ui.materials(s, exe)
		if e != nil {
			return e
		}
	}
	tool, e := stage(s, f)
	if e != nil {
		return e
	}
	folder, e := materialDir(s.work, f)
	if e != nil {
		return e
	}
	defer os.RemoveAll(folder)
	args := append([]string{"--project-dir", s.project}, materialArgs(folder, f)...)
	if e = invoke(tool, append([]string{"package-verify"}, args...)...); e != nil {
		return e
	}
	if fresh {
		if e = ui.saveKit(s, f); e != nil {
			return e
		}
	}
	if s.op == "3" {
		return nil
	}
	return ui.apply(s, f, tool, folder, args)
}
func (ui member) apply(s selection, f files, tool, folder string, args []string) error {
	var e error
	if s.op == "2" {
		if ui.ask("请退出全部 Host 并确认后端停止。已停止请输入 STOP：") != "STOP" {
			return help
		}
		if e = retain(s, f); e != nil {
			return e
		}
		fmt.Fprintln(ui.out, "请保留恢复入口与原版材料：", filepath.Join(s.work, "retained", exeName()))
		if gitRoute(s.kind) {
			return ui.git(s, f, folder, "")
		}
		if e = ui.call(tool, append([]string{"package-doctor"}, args...)...); e != nil {
			return e
		}
		args = append(args, "--hosts-stopped")
	}
	mode := map[string]string{"1": "install", "2": "package-upgrade"}[s.op]
	if e = ui.call(tool, append([]string{mode}, args...)...); e != nil {
		return e
	}
	fmt.Fprintln(ui.out, "操作完成，版本", version, "本地协议通过。请按手册检查配置及 Host 入口。供应商未验证。")
	return nil
}

// Never select an operation based on filesystem enumeration order.
func records(project string) []string {
	home := filepath.Join(os.Getenv("LOCALAPPDATA"), "ZhenzhenMaintenance")
	var result []string
	entries, _ := os.ReadDir(home)
	for _, item := range entries {
		path := filepath.Join(home, item.Name(), "manifest.json")
		if !item.IsDir() || !plain(path) {
			continue
		}
		b, e := small(path)
		var row struct{ Root string }
		if e == nil && json.Unmarshal(b, &row) == nil && (project == "" || strings.EqualFold(row.Root, project)) {
			result = append(result, path)
		}
	}
	return result
}
func recoveryMode(source, tool, route, op string) string {
	if tool == "" && route == "" && gitRoute("Git "+source) {
		if op == "5" {
			return "rollback"
		}
		return "rollback-only"
	}
	if tool == "" || route == "" || source != route {
		return ""
	}
	return map[string]string{"4": "package-resume", "5": "package-rollback"}[op]
}
func (ui member) restore(s selection) error {
	f, e := ui.retained(s)
	if e != nil {
		return e
	}
	payload, e := toolFiles(f)
	if e != nil || verifyDir(toolPath(s), payload) != nil {
		return invalid
	}
	return ui.resume(s, f, operations(s))
}
func (ui member) resume(s selection, f files, rows []operation) error {
	var manifest string
	for i, m := range rows {
		fmt.Fprintln(ui.out, i+1, m.ID, "原版本", m.Version, m.Phase, m.Action)
	}
	if len(rows) == 0 {
		return errors.New("未找到可核验的同实例记录，请保留现场并使用原版维护工具")
	}
	sel := ui.ask("选择本实例原操作序号（其他取消）：")
	for i, m := range rows {
		if sel == fmt.Sprint(i+1) {
			if !m.allowed(s.op) {
				return errors.New("该阶段不支持此操作，请按原清单提示选择")
			}
			manifest = m.Path
		}
	}
	if manifest == "" {
		return help
	}
	data, e := small(manifest)
	var row struct {
		Tool, Version, After, Before string
		Route                        struct{ Source struct{ Version string } }
	}
	if e != nil || json.Unmarshal(data, &row) != nil {
		return help
	}
	source := row.Route.Source.Version
	if source == "" {
		source = row.Version
	}
	if !validVersion.MatchString(source) {
		return help
	}
	fmt.Fprintln(ui.out, "原版本", source, "。恢复将使用原清单，可能切换应用目录。")
	if ui.ask("确认已停机并执行所选操作请输入 STOP：") != "STOP" {
		return help
	}
	if row.After != commit || len(row.Before) != 40 {
		return invalid
	}
	mode := recoveryMode(source, row.Tool, row.Route.Source.Version, s.op)
	if mode == "" {
		return invalid
	}
	if mode == "rollback" || mode == "rollback-only" {
		if s.op != "5" {
			return errors.New("Git 路径请单独选择回滚到原版")
		}
		if e = ui.git(s, f, filepath.Join(s.work, "retained"), manifest); e == nil {
			fmt.Fprintln(ui.out, "已回滚到 Git", source)
		}
		return e
	}
	if row.Route.Source.Version == "" || !strings.EqualFold(row.Tool, toolPath(s)) {
		return help
	}
	e = ui.call(filepath.Join(toolPath(s), "python.exe"), mode, "--project-dir", s.project, "--manifest", manifest, "--hosts-stopped")
	if e == nil {
		actual := version
		if s.op == "5" {
			actual = source
		}
		fmt.Fprintln(ui.out, "原清单操作完成，返回版本", actual, "请核对协议。供应商未验证。")
	}
	return e
}
func (ui console) retained(s selection) (files, error) {
	// The embedded proof pin, not the retained directory, authenticates the bundle.
	dir := filepath.Join(s.work, "retained")
	if !plain(dir) {
		return nil, invalid
	}
	b, e := small(filepath.Join(dir, proofName))
	if e != nil || digest(b).Hash != proofHash {
		return nil, invalid
	}
	var p struct{ Files map[string]pin }
	if json.Unmarshal(b, &p) != nil {
		return nil, invalid
	}
	f := files{proofName: b}
	for n, v := range map[string]pin{bundleName(): p.Files[bundleName()], runtimeName: runtimePin} {
		path := filepath.Join(dir, n)
		info, e := os.Stat(path)
		if e != nil || !plain(path) || info.Size() != int64(v.Size) {
			return nil, invalid
		}
		f[n], e = os.ReadFile(path)
		if e != nil || digest(f[n]) != v {
			return nil, invalid
		}
	}
	return f, nil
}
func retain(s selection, f files) error {
	dir := filepath.Join(s.work, "retained")
	for _, n := range []string{proofName, bundleName(), runtimeName, exeName()} {
		path := filepath.Join(dir, n)
		if !plain(path) {
			return invalid
		}
		if present(path) {
			b, e := os.ReadFile(path)
			if e != nil || digest(b) != digest(f[n]) {
				return invalid
			}
		} else if create(path, f[n]) != nil {
			return help
		}
	}
	return nil
}
func pythonFinder(uv string) *exec.Cmd {
	cmd := exec.Command(uv, "--no-config", "python", "find", "--offline", "--no-python-downloads", "3.12.14")
	cmd.Env = safeEnv()
	return cmd
}
func gitResult(mode string, out []byte, manifest string) bool {
	text := strings.TrimSpace(string(out))
	fields := strings.Fields(text[strings.LastIndex(text, "\n")+1:])
	if len(fields) == 4 && mode == "upgrade" && fields[0] == "UPGRADE_OK" && fields[1] == "v"+version && fields[2] == commit {
		return len(fields[3]) == 32
	}
	return mode == "rollback" && len(fields) == 3 && fields[0] == "ROLLBACK_OK" && matchesBackup(manifest, fields[1], fields[2], true)
}
func (ui console) git(s selection, f files, dir, manifest string) error {
	uv, e := exec.LookPath("uv.exe")
	if e != nil {
		return help
	}
	uvx, e := exec.LookPath("uvx.exe")
	if e != nil {
		return help
	}
	python, e := pythonFinder(uv).Output()
	if e != nil {
		return errors.New("Git 原目录需要兼容的 uv、uvx 和 Python 3.12.14，请按手册准备隔离环境")
	}
	bundle, e := unpack(f[bundleName()], 512<<20)
	if e != nil {
		return e
	}
	wheels := filepath.Join(s.work, "wheels")
	payload := files{}
	for n, b := range bundle {
		if strings.HasPrefix(n, "wheels/") && strings.HasSuffix(n, ".whl") {
			name := strings.TrimPrefix(n, "wheels/")
			payload[name] = b
			path := filepath.Join(wheels, name)
			if !present(path) && create(path, b) != nil {
				return help
			}
		}
	}
	if !plain(wheels) || verifyDir(wheels, payload) != nil {
		return invalid
	}
	base := filepath.Join(os.Getenv("LOCALAPPDATA"), "ZhenzhenSeedanceVideo")
	args := []string{"--project-dir", s.project, "--uvx", uvx, "--target-uv", uv, "--restore-uv", uv}
	flags := []string{"--bundle", filepath.Join(dir, bundleName()), "--bundle-sha256", digest(f[bundleName()]).Hash, "--hosts-stopped"}
	for _, field := range []string{"state", "output"} {
		name := field
		if name == "output" {
			name = "outputs"
		}
		p := ui.ask(field + " 数据目录，回车使用 " + filepath.Join(base, name))
		if p == "" {
			p = filepath.Join(base, name)
		}
		if !plain(p) {
			return help
		}
		flags = append(flags, "--"+field+"-dir", p)
	}
	runCLI := func(mode string, params []string) error {
		cmd := exec.Command(uvx, append([]string{"--no-config", "--offline", "--no-python-downloads", "--python", strings.TrimSpace(string(python)), "--no-index", "--find-links", wheels, "--from", filepath.Join(wheels, "zhenzhen_seedance_maintenance-"+version+"-py3-none-any.whl"), "seedance-maintenance", mode}, params...)...)
		cmd.Dir = s.work
		cmd.Env = safeEnv()
		if manifest != "" {
			cmd.Env = append(cmd.Env, "UV_OFFLINE=1")
		}
		out, err := cmd.Output()
		if err != nil {
			return help
		}
		if mode == "doctor" {
			var d struct {
				Supported   bool `json:"supported_source"`
				Maintenance string
			}
			if json.Unmarshal(out, &d) != nil || !d.Supported || d.Maintenance != version {
				return help
			}
		} else if !gitResult(mode, out, manifest) {
			return help
		}
		return nil
	}
	var err error
	if manifest != "" {
		err = runCLI("rollback", append(append(args, flags...), "--manifest", manifest))
	} else {
		args = append(args, "--tag", "v"+version, "--expected-commit", commit)
		if runCLI("doctor", args) != nil {
			return help
		}
		err = runCLI("upgrade", append(append(args, flags...), "--notice", filepath.Join(dir, notice), "--trusted-sha256", digest(f[notice]).Hash, "--proof-sha256", proofHash, "--proof-size", proofSize))
	}
	if err == nil {
		fmt.Fprintln(ui.out, "Git 操作完成，请复核当前版本。")
	}
	return err
}
