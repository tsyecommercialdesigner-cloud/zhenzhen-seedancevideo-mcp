// Windows x64 member entry. Never execute a script from the download directory.
package main

import (
	"bufio"
	"encoding/json"
	"fmt"
	"io"
	"os"
	"path/filepath"
	"regexp"
	"strings"
	"syscall"
)

const product = "zhenzhen-seedancevideo-mcp"
const menu = "1 首次安装   2 升级   3 制作离线包   4 恢复中断操作   5 回滚   6 只读检查   0 退出"

var version = "development"
var validVersion = regexp.MustCompile(`^[0-9]+\.[0-9]+\.[0-9]+$`)

type console struct {
	in  *bufio.Scanner
	out io.Writer
}

func (ui console) ask(prompt string) string {
	fmt.Fprint(ui.out, prompt+" ")
	if !ui.in.Scan() {
		return ""
	}
	return strings.TrimSpace(ui.in.Text())
}
func present(p string) bool { _, err := os.Lstat(p); return err == nil }
func plain(p string) bool {
	if !filepath.IsAbs(p) || strings.HasPrefix(p, `\\`) || strings.Contains(p[2:], ":") {
		return false
	}
	for {
		s, e := os.Lstat(p)
		if e == nil {
			if s.Sys().(*syscall.Win32FileAttributeData).FileAttributes&syscall.FILE_ATTRIBUTE_REPARSE_POINT != 0 {
				return false
			}
		} else if !os.IsNotExist(e) {
			return false
		}
		next := filepath.Dir(p)
		if next == p {
			return true
		}
		p = next
	}
}
func inspect(p string) string {
	if !plain(p) {
		return "未知"
	}
	items, err := os.ReadDir(p)
	if os.IsNotExist(err) || err == nil && len(items) == 0 {
		return "空目录"
	}
	if err != nil {
		return "未知"
	}
	meta := filepath.Join(p, "application.json")
	git := filepath.Join(p, ".git")
	if present(git) && !present(meta) && plain(git) && plain(filepath.Join(p, "pyproject.toml")) {
		b, e := small(filepath.Join(p, "pyproject.toml"))
		if e == nil && strings.Contains(string(b), product) {
			m := regexp.MustCompile(`(?m)^version\s*=\s*"([0-9.]+)"`).FindSubmatch(b)
			if len(m) == 2 && validVersion.Match(m[1]) {
				return "Git " + string(m[1])
			}
		}
	}
	if present(meta) && !present(git) && plain(meta) {
		var v struct{ Version string }
		b, e := small(meta)
		if e == nil && json.Unmarshal(b, &v) == nil && validVersion.MatchString(v.Version) {
			return "完整包 " + v.Version
		}
	}
	return "未知"
}
func small(p string) ([]byte, error) {
	f, e := os.Open(p)
	if e != nil {
		return nil, e
	}
	defer f.Close()
	return io.ReadAll(io.LimitReader(f, 4000000))
}

type selection struct{ op, project, work, kind string }

func (ui console) selectTarget(op string) (selection, bool) {
	return ui.choose(op, present(`D:\`))
}
func (ui console) choose(op string, hasD bool) (selection, bool) {
	return ui.chooseWithin(op, hasD, selection{})
}
func (ui console) chooseWithin(op string, hasD bool, fixed selection) (selection, bool) {
	var s selection
	def := ""
	if hasD {
		def = `D:\MCP\` + product
	}
	known := map[string]bool{}
	for _, m := range records("") {
		b, err := small(m)
		var row struct{ Root string }
		if err == nil && json.Unmarshal(b, &row) == nil && plain(row.Root) && !known[row.Root] {
			known[row.Root] = true
			fmt.Fprintln(ui.out, "已有记录，请核对目录：", row.Root)
		}
	}
	if len(known) > 1 || !hasD {
		def = ""
		fmt.Fprintln(ui.out, "请明确填写要操作的应用目录，留空取消。")
	}
	prompt := "应用目录（绝对路径）："
	if def != "" {
		prompt = "应用目录（绝对路径，回车使用 " + def + "）"
	}
	p := ui.ask(prompt)
	if p == "" {
		p = def
	}
	p = filepath.Clean(p)
	if !plain(p) || !plain(filepath.Dir(p)) || filepath.Dir(p) == p || !present(filepath.VolumeName(p)+`\`) {
		fmt.Fprintln(ui.out, "请选择有效的本地绝对路径")
		return s, false
	}
	work := filepath.Join(filepath.Dir(p), ".maintenance", product, "v"+version)
	if fixed.project != "" {
		if p != fixed.project {
			return s, false
		}
		work = fixed.work
	}
	if !plain(work) || strings.EqualFold(filepath.Base(p), ".maintenance") {
		fmt.Fprintln(ui.out, "请选择独立于维护目录的应用目录")
		return s, false
	}
	kind := inspect(p)
	if instances := records(p); len(instances) > 0 {
		fmt.Fprintln(ui.out, "发现本实例维护记录", len(instances), "项。中断时先选 4 恢复或 5 回滚，以原清单核验结果为准。")
	}
	if (op == "1" || op == "2") && present(filepath.Join(os.Getenv("LOCALAPPDATA"), "ZhenzhenSeedanceVideo", "runtime", "package.pending")) {
		fmt.Fprintln(ui.out, "发现未完成的包操作，请先按原清单恢复。")
		return s, false
	}

	fmt.Fprintf(ui.out, "应用 %s（%s，身份待复核）\n维护 %s\n目标 v%s\n", p, kind, work, version)
	if op == "6" {
		fmt.Fprintln(ui.out, "只读检查：仅检查本地布局。协议、来源兼容性和供应商均未核验。请先确认目录和恢复记录。")
		return s, false
	}
	if op == "1" && kind != "空目录" || op == "2" && (kind == "未知" || kind == "空目录" || kind == "完整包 "+version || kind == "Git "+version) {
		fmt.Fprintln(ui.out, "请先确认安装来源、当前版本或选择空目录，未覆盖任何文件。")
		return s, false
	}
	action := map[string]string{"1": "联网准备或复验本地包，安装至空目录", "2": "准备升级，备份配置、任务库和产物，切换版本", "3": "只制作个人离线包，不修改应用", "4": "按原清单恢复中断操作", "5": "按原清单恢复原版，保留新增数据"}[op]
	return selection{op, p, work, kind}, ui.ask(action+"。输入 YES 确认，其他输入取消：") == "YES"
}

// Windows PowerShell can prefix the first piped menu answer with a UTF-8 BOM.
func (ui console) menuChoice(prompt string, first bool) string {
	answer := ui.ask(prompt)
	if first {
		return strings.TrimPrefix(answer, "\ufeff")
	}
	return answer
}

func (ui console) run() {
	for first := true; ; first = false {
		fmt.Fprintf(ui.out, "\nSeedance Windows x64 安装与维护 v%s\n%s\n", version, menu)
		op := ui.menuChoice("请选择：", first)
		if op == "" || op == "0" {
			return
		}
		if len(op) != 1 || op < "1" || op > "6" {
			continue
		}
		if s, ok := ui.selectTarget(op); ok {
			if err := ui.execute(s); err != nil {
				fmt.Fprintln(ui.out, "未完成：", err, "。请保留原件和恢复记录，核对版本及材料后重试。")
			}
			ui.ask("按回车返回菜单。")
		}
	}
}
func main() {
	if len(os.Args) == 2 && os.Args[1] == "--version" {
		fmt.Println(version)
		return
	}
	if len(os.Args) == 3 && os.Args[1] == "--sandbox-rehearsal" {
		ui := console{bufio.NewScanner(os.Stdin), os.Stdout}
		if ui.sandbox(os.Args[2]) != nil {
			os.Exit(1)
		}
		return
	}
	if len(os.Args) != 1 {
		os.Exit(2)
	}
	console{bufio.NewScanner(os.Stdin), os.Stdout}.run()
}
