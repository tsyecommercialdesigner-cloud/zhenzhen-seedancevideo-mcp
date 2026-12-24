package main

import (
	"archive/zip"
	"bufio"
	"bytes"
	"fmt"
	"os"
	"path/filepath"
	"strings"
	"testing"
)

func TestCandidateBoundary(t *testing.T) {
	f := fixture(t)
	exe := f[exeName()]
	var idx releaseIndex
	if decode(f[index], &idx) != nil || idx.valid(exe, true) {
		t.Fatal("publication used as rehearsal")
	}
	idx.Status = "candidate"
	idx.Publish = 0
	idx.PublishAttempt = 0
	idx.Release = 1
	if !idx.valid(exe, true) || idx.valid(exe, false) {
		t.Fatal("candidate boundary")
	}
	for _, state := range []string{"revoked", "candidate", "published"} {
		idx.Status = state
		idx.Run = 999
		if idx.valid(exe, false) {
			t.Fatal(state)
		}
	}
	if guest() {
		t.Fatal("guest controls open")
	}
	for i := 0; i < 6; i++ {
		requests := 0
		_, err := obtain(exe, func(url string, limit int) ([]byte, error) {
			if strings.Contains(url, "api.github") || strings.Contains(url, "graphql") {
				t.Fatal("API")
			}
			requests++
			if requests == i+1 {
				return nil, offline
			}
			return f[filepath.Base(url)], nil
		})
		if err == nil || requests != i+1 {
			t.Fatal("unexpected retry")
		}
	}
}
func TestReadOnlyAndChoose(t *testing.T) {
	dir := t.TempDir()
	t.Setenv("LOCALAPPDATA", dir)
	p := filepath.Join(dir, "实例 1")
	for _, n := range []string{".env", "tasks.sqlite3"} {
		if create(filepath.Join(p, n), []byte("private")) != nil {
			t.Fatal()
		}
	}
	var out bytes.Buffer
	ui := console{bufio.NewScanner(strings.NewReader("\nYES\n")), &out}
	if _, ok := ui.choose("1", false); ok {
		t.Fatal("no D")
	}
	for i := 1; i <= 2; i++ {
		if create(filepath.Join(dir, "ZhenzhenMaintenance", fmt.Sprint(i), "manifest.json"), js(map[string]string{"root": filepath.Join(dir, fmt.Sprint("实例 ", i))})) != nil {
			t.Fatal()
		}
	}
	ui = console{bufio.NewScanner(strings.NewReader("\nYES\n")), &out}
	if _, ok := ui.choose("1", true); ok || !strings.Contains(out.String(), "实例 2") {
		t.Fatal()
	}
	ui = console{bufio.NewScanner(strings.NewReader("6\n" + p + "\n0\n")), &out}
	ui.run()
	for _, n := range []string{".env", "tasks.sqlite3"} {
		b, e := small(filepath.Join(p, n))
		if e != nil || string(b) != "private" || strings.Contains(out.String(), "private") || !strings.Contains(out.String(), "未核验") {
			t.Fatal()
		}
	}
}
func TestUntrustedOutput(t *testing.T) {
	fixture(t)
	for _, m := range []string{"install", "package-doctor", "package-upgrade", "package-rollback", "package-resume", "package-verify"} {
		for _, b := range []string{"OK", "{}", `{"result":"INSTALL_OK"}`, `{"blockers":[],"action":"stop"}`} {
			if verifiedResult(m, []byte(b)) {
				t.Fatal(m)
			}
		}
	}
}
func TestLinksAndLimits(t *testing.T) {
	for _, mode := range []os.FileMode{0600, os.ModeSymlink | 0777} {
		var b bytes.Buffer
		z := zip.NewWriter(&b)
		h := &zip.FileHeader{Name: "child"}
		h.SetMode(mode)
		w, _ := z.CreateHeader(h)
		w.Write([]byte("too long"))
		z.Close()
		limit := 2
		if mode&os.ModeSymlink != 0 {
			limit = 500
		}
		if _, err := unpack(b.Bytes(), limit); err == nil {
			t.Fatal("unsafe entry")
		}
	}
}

func TestRoutesAndRecovery(t *testing.T) {
	fixture(t)
	for _, v := range []string{"0.1.0", "0.1.1", "0.1.2"} {
		if !gitRoute("Git "+v) || recoveryMode(v, "", "", "4") != "rollback-only" || recoveryMode(v, "", "", "5") != "rollback" {
			t.Fatal(v)
		}
	}
	for _, v := range []string{"0.1.3", "0.1.5", "1.0.0"} {
		if gitRoute("Git "+v) || recoveryMode(v, "tool", v, "4") != "package-resume" || recoveryMode(v, "tool", v, "5") != "package-rollback" || recoveryMode(v, "", "", "5") != "" {
			t.Fatal(v)
		}
	}
	backup := strings.Repeat("d", 32)
	if gitResult("upgrade", []byte("UPGRADE_OK fake"), "") || !gitResult("upgrade", []byte("info\nUPGRADE_OK v"+version+" "+commit+" "+backup+"\r\n"), "") {
		t.Fatal("identity")
	}
	s := selection{work: t.TempDir(), project: t.TempDir(), op: "4"}
	t.Setenv("LOCALAPPDATA", t.TempDir())
	if create(filepath.Join(os.Getenv("LOCALAPPDATA"), "ZhenzhenSeedanceVideo", "runtime", "package.pending"), []byte(backup)) != nil {
		t.Fatal()
	}
	ui := console{bufio.NewScanner(strings.NewReader(s.project + "\nYES\n")), &bytes.Buffer{}}
	if _, ok := ui.choose("1", false); ok {
		t.Fatal("pending operation")
	}
}

func TestRetainWithoutTarget(t *testing.T) {
	f := fixture(t)
	base := t.TempDir()
	s := selection{project: filepath.Join(base, "gone"), work: filepath.Join(base, "private"), op: "5"}
	if retain(s, f) != nil || retain(s, f) != nil {
		t.Fatal("preserve originals")
	}
	if !present(filepath.Join(s.work, "retained", exeName())) {
		t.Fatal("entry lost")
	}
	out, err := (console{}).retained(s)
	if err != nil || digest(out[bundleName()]) != digest(f[bundleName()]) || present(s.project) {
		t.Fatal("unexpected fallback")
	}
	if os.WriteFile(filepath.Join(s.work, "retained", bundleName()), []byte("changed"), 0600) != nil {
		t.Fatal()
	}
	if _, err = (console{}).retained(s); err == nil || retain(s, f) == nil {
		t.Fatal("unexpected replacement")
	}
}

func TestFirstMenuBOM(t *testing.T) {
	for _, op := range []string{"3", "prepare", "1", "2", "4", "5"} {
		for _, prefix := range []string{"", "\ufeff"} {
			input := prefix + op + "\r\n\ufeffYES\r\n\ufeff2\r\n"
			ui := console{bufio.NewScanner(strings.NewReader(input)), &bytes.Buffer{}}
			if ui.menuChoice("", true) != op || ui.ask("") != "\ufeffYES" || ui.menuChoice("", false) != "\ufeff2" {
				t.Fatal("only the initial menu answer may lose a single BOM")
			}
		}
	}
	ui := console{bufio.NewScanner(strings.NewReader("\ufeff\ufeff3\n")), &bytes.Buffer{}}
	if ui.menuChoice("", true) != "\ufeff3" {
		t.Fatal("unexpected normalization of multiple BOMs")
	}
}
