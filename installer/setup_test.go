package main

import (
	"archive/zip"
	"bufio"
	"bytes"
	"encoding/json"
	"fmt"
	"net/http"
	"os"
	"path/filepath"
	"strings"
	"testing"
)

func TestMenu(t *testing.T) {
	p := filepath.Join(t.TempDir(), "我的 MCP")
	for _, args := range []string{"6\n" + p + "\n", "1\n" + p + "\nNO\n", "2\n" + p + "\n", "3\n" + p + "\nNO\n"} {
		var out bytes.Buffer
		console{bufio.NewScanner(strings.NewReader(args + "0\n")), &out}.run()
		if present(p) || present(filepath.Join(filepath.Dir(p), ".maintenance")) || !strings.Contains(out.String(), "恢复中断操作") {
			t.Fatal(out.String())
		}
	}
	if os.Mkdir(p, 0700) != nil {
		t.Fatal()
	}
	if create(filepath.Join(p, ".env"), []byte("PRIVATE")) != nil {
		t.Fatal()
	}
	if inspect(p) != "未知" {
		t.Fatal()
	}
	if create(filepath.Join(p, "application.json"), []byte(`{"version":"0.1.5"}`)) != nil || inspect(p) != "完整包 0.1.5" {
		t.Fatal()
	}
	if os.Mkdir(filepath.Join(p, ".git"), 0700) != nil || inspect(p) != "未知" {
		t.Fatal()
	}
}
func js(x any) []byte { b, _ := json.Marshal(x); return b }
func fixture(t *testing.T) files {
	return fixtureWith(t, []byte("test launcher"), []byte("runtime"), []byte("bundle"))
}
func fixtureWith(t *testing.T, exe, rt, bundle []byte) files {
	a, b, c, d, e, g, h := version, commit, run, attempt, proofHash, proofSize, runtimePin
	t.Cleanup(func() { version, commit, run, attempt, proofHash, proofSize, runtimePin = a, b, c, d, e, g, h })
	version = "1.2.3"
	commit = strings.Repeat("a", 40)
	run = "42"
	attempt = "1"
	f := files{exeName(): exe, bundleName(): bundle, runtimeName: rt}
	runtimePin = digest(f[runtimeName])
	entries := map[string]pin{}
	for _, n := range []string{bundleName(), "zhenzhen_seedancevideo_mcp-1.2.3.tar.gz", "zhenzhen_seedancevideo_mcp-1.2.3-py3-none-any.whl"} {
		if n != bundleName() {
			f[n] = []byte(n)
		}
		entries[n] = digest(f[n])
		f[sums] = append(f[sums], []byte(entries[n].Hash+"  "+n+"\n")...)
	}
	entries[sums] = digest(f[sums])
	row := map[string]any{"tag": "v" + version, "version": version, "repository": repo, "sha": commit, "run_id": 42, "attempt": 1, "files": entries}
	f[proofName] = js(row)
	ref := digest(f[proofName])
	proofHash = ref.Hash
	proofSize = fmt.Sprint(ref.Size)
	entries[proofName] = ref
	row["assets"] = entries
	row["release_id"] = 13
	row["status"] = "published"
	f[notice] = js(row)
	f[index] = js(releaseIndex{repo, "v" + version, commit, "published", "win_amd64", exeName(), 42, 1, 53, 13, 1, digest(f[exeName()]), digest(f[notice]), ref})
	return f
}
func TestTrustAndCarry(t *testing.T) {
	f := fixture(t)
	get := func(target string, limit int) ([]byte, error) {
		if strings.Contains(target, "api.github") || !strings.HasPrefix(target, "https://") {
			t.Fatal(target)
		}
		return f[filepath.Base(target)], nil
	}
	valid, err := obtain(f[exeName()], get)
	if err != nil {
		t.Fatal(err)
	}
	data, e := pack(valid)
	if e != nil {
		t.Fatal(e)
	}
	r := pins(data, f)
	if _, e = local(data, f[exeName()], r); e != nil {
		t.Fatal(e)
	}
	for _, name := range names() {
		old := f[name]
		f[name] = append([]byte("x"), old...)
		if _, e = obtain(f[exeName()], get); e == nil {
			t.Fatal(name)
		}
		tampered, _ := pack(f)
		r.Kit = digest(tampered)
		if _, e = local(tampered, valid[exeName()], r); e == nil {
			t.Fatal(name)
		}
		f[name] = old
	}
	if _, e = obtain(f[exeName()], func(string, int) ([]byte, error) { return nil, offline }); e == nil {
		t.Fatal()
	}
}
func TestArchive(t *testing.T) {
	for _, n := range []string{"../unsafe", "/evil", "CON", "name.", "one:two", "bad\\path", "NAME", "name/child"} {
		var b bytes.Buffer
		z := zip.NewWriter(&b)
		z.Create("name")
		z.Create(n)
		z.Close()
		if _, e := unpack(b.Bytes(), 400); e == nil {
			t.Fatal(n)
		}
	}
}
func TestNetwork(t *testing.T) {
	t.Setenv("GH_TOKEN", "PRIVATE")
	t.Setenv("GITHUB_TOKEN", "PRIVATE")
	t.Setenv("HTTPS_PROXY", "http://localhost:1234")
	env := strings.Join(safeEnv(), "\n")
	if strings.Contains(env, "TOKEN=PRIVATE") || !strings.Contains(env, "localhost:1234") {
		t.Fatal()
	}
	from, _ := http.NewRequest("GET", "https://github.com/a", nil)
	for _, host := range []string{"https://api.github.com", "https://elsewhere.invalid", "http://release-assets.githubusercontent.com"} {
		req, _ := http.NewRequest("GET", host, nil)
		if redirect(req, []*http.Request{from}) == nil {
			t.Fatal(host)
		}
	}
}
func TestSameInstance(t *testing.T) {
	dir := t.TempDir()
	t.Setenv("LOCALAPPDATA", dir)
	for i, p := range []string{"other", "mine", "mine"} {
		if create(filepath.Join(dir, "ZhenzhenMaintenance", fmt.Sprint(i), "manifest.json"), js(map[string]string{"root": p})) != nil {
			t.Fatal()
		}
	}
	if len(records("mine")) != 2 {
		t.Fatal()
	}
}
