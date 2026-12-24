package main

import (
	"encoding/json"
	"fmt"
	"os"
	"os/user"
	"path/filepath"
	"strings"
)

// Guest-only writes target the fixed disposable instance. No published receipts.
const guestObserver = "C:\\Input\\guest_observer.py"

func guest() bool {
	u, e := user.Current()
	exe, err := os.Executable()
	return e == nil && err == nil && u.Uid == "S-1-5-18" && strings.EqualFold(filepath.Dir(exe), `C:\Input`) && strings.HasSuffix(strings.ToLower(os.Getenv("USERPROFILE")), `\systemprofile`) && os.Getenv("GITHUB_TOKEN") == "" && os.Getenv("GH_TOKEN") == ""
}
func (ui console) sandbox(expected string) error {
	if !guest() || !validHash(expected) {
		return invalid
	}
	exe, e := self()
	if e != nil {
		return invalid
	}
	s := selection{work: "C:\\单包 验收", project: "C:\\MCP"}
	return ui.rehearse(s, exe, expected, "C:\\Input\\kit.zip")
}
func (ui console) rehearse(s selection, exe []byte, expected, kit string) error {
	var e error
	fmt.Fprintln(ui.out, "仅限候选演练", menu)
	op := ui.menuChoice("演练操作：", true)
	stages := map[string]string{"1": "install", "2": "upgrade", "4": "continued", "5": "rollback"}
	if op != "prepare" && op != "3" {
		if stages[op] == "" {
			return invalid
		}
		selected, ok := ui.chooseWithin(op, false, s)
		if !ok || selected.project != s.project {
			return invalid
		}
		s.op = op
		s.kind = selected.kind
		if op == "2" && s.kind != "Git 0.1.3" && s.kind != "完整包 0.1.3" {
			return invalid
		}
	}
	run := member{ui, func(python string, args ...string) error {
		return invokeObserved(python, filepath.Join("C:\\Results", stages[op]), args...)
	}}
	if op == "4" || op == "5" {
		return run.executeWith(s, nil)
	}
	var f files
	if op == "3" {
		var requests []string
		f, e = acquire(exe, func(url string, limit int) ([]byte, error) {
			n := filepath.Base(url)
			if n != index && n != notice {
				requests = append(requests, n)
			}
			if url == runtimeURL {
				return download(url, limit)
			}
			return os.ReadFile(filepath.Join(`C:\Input`, n))
		}, true)
		if e != nil || digest(f[notice]).Hash != expected {
			return invalid
		}
		b, _ := json.Marshal(requests)
		if create(`C:\Results\requests.json`, b) != nil {
			return invalid
		}
	} else {
		data, e := os.ReadFile(kit)
		if e != nil || digest(data).Hash != expected {
			return invalid
		}
		items, e := unpack(data, 125000000)
		if e != nil || len(items) != len(names()) || digest(items[exeName()]) != digest(exe) {
			return invalid
		}
		f, e = acquire(exe, func(url string, limit int) ([]byte, error) { return items[filepath.Base(url)], nil }, true)
		if e != nil {
			return invalid
		}
	}
	if op == "1" || op == "2" {
		return run.executeWith(s, f)
	}
	tool, e := stage(s, f)
	if e != nil {
		return e
	}
	path := filepath.Join(s.work, "materials")
	for _, n := range []string{proofName, notice, sums, runtimeName, bundleName()} {
		if create(filepath.Join(path, n), f[n]) != nil {
			return invalid
		}
	}
	if e = invoke(tool, append([]string{"package-verify", "--project-dir", s.project}, materialArgs(path, f)...)...); e != nil {
		return e
	}
	if op == "3" {
		out, e := pack(f)
		if e != nil {
			return invalid
		}
		return create(`C:\Results\kit.zip`, out)
	}
	return retain(s, f)
}
