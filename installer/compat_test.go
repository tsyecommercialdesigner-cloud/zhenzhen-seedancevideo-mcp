package main

import (
	"encoding/json"
	"fmt"
	"os"
	"os/exec"
	"path/filepath"
	"testing"
)

// Optional local fixture: original release bytes, independently pinned notice and runtime.
func TestV015Payload(t *testing.T) {
	dir := os.Getenv("SEEDANCE_V015_FIXTURE")
	if dir == "" {
		t.Skip("no historical release fixture")
	}
	oldVersion, oldCommit := version, commit
	t.Cleanup(func() { version, commit = oldVersion, oldCommit })
	version = "0.1.5"
	commit = "ac53b902e6850a93aae55798b98c6c6038d4cd1d"
	f := files{}
	for _, n := range []string{notice, proofName, sums, bundleName(), runtimeName} {
		b, e := os.ReadFile(filepath.Join(dir, n))
		if e != nil {
			t.Fatal(e)
		}
		f[n] = b
	}
	if digest(f[notice]).Hash != "3022cb71c14b271fc7e78316952dd38d80488f1479658feb129b68353b975753" {
		t.Fatal("notice")
	}
	var n struct{ Assets map[string]pin }
	if json.Unmarshal(f[notice], &n) != nil {
		t.Fatal("notice")
	}
	for _, k := range []string{proofName, sums, bundleName()} {
		if digest(f[k]) != n.Assets[k] {
			t.Fatal(k)
		}
	}
	s := selection{work: t.TempDir()}
	tool, e := stage(s, f)
	if e != nil {
		t.Fatal(e)
	}
	cmd := exec.Command(tool, "-I", "-B", "-c", "from pathlib import Path;import sys;from seedance_maintenance.package_install import official;print(official(Path(sys.argv[1]),*sys.argv[2:])[2]['version'])", dir, "v"+version, commit, digest(f[notice]).Hash)
	cmd.Dir = s.work
	cmd.Env = safeEnv()
	result, e := cmd.CombinedOutput()
	if e != nil {
		t.Fatal(e, string(result))
	}
	if fmt.Sprint(string(result)) != "0.1.5\r\n" && string(result) != "0.1.5\n" {
		t.Fatal(string(result))
	}
	// Exercise the old payload through the new transport, with no network.
	fixture(t)
	version = "0.1.5"
	commit = "ac53b902e6850a93aae55798b98c6c6038d4cd1d"
	run = "51315600073"
	runtimePin = digest(f[runtimeName])
	ref := digest(f[proofName])
	proofHash = ref.Hash
	proofSize = fmt.Sprint(ref.Size)
	exe, err := self()
	if err != nil {
		t.Fatal(err)
	}
	f[exeName()] = exe
	f[index] = js(releaseIndex{repo, "v" + version, commit, "published", "win_amd64", exeName(), 51315600073, 1, 51472015547, 495421254, 1, digest(exe), digest(f[notice]), ref})
	// Only the launcher is a member input. Serve immutable local fixture bytes.
	obtained, err := obtain(exe, func(url string, max int) ([]byte, error) {
		raw, ok := f[filepath.Base(url)]
		if !ok || len(raw) > max {
			return nil, invalid
		}
		return raw, nil
	})
	if err != nil {
		t.Fatal(err)
	}
	data, err := pack(obtained)
	if err != nil {
		t.Fatal(err)
	}
	carried, err := local(data, exe, pins(data, f))
	if err != nil {
		t.Fatal(err)
	}
	target := t.TempDir()
	t.Setenv("LOCALAPPDATA", filepath.Join(target, "local"))
	t.Setenv("APPDATA", filepath.Join(target, "roaming"))
	t.Setenv("USERPROFILE", target)
	project := filepath.Join(target, "我的 MCP")
	// Recreate the verified directory solely from the carried kit.
	dest := selection{work: filepath.Join(target, "private"), project: project}
	tool, err = stage(dest, carried)
	if err != nil {
		t.Fatal(err)
	}
	inputs, err := materialDir(dest.work, carried)
	if err != nil {
		t.Fatal(err)
	}
	args := append([]string{"install", "--project-dir", project}, materialArgs(inputs, carried)...)
	if err = invoke(tool, args...); err != nil {
		t.Fatal(err)
	}
	if inspect(project) != "完整包 0.1.5" || invoke(tool, args...) == nil {
		t.Fatal("install identity/repeat")
	}
	if create(filepath.Join(toolPath(dest), "unexpected"), []byte("x")) != nil {
		t.Fatal()
	}
	if _, e = stage(dest, carried); e == nil {
		t.Fatal("accepted changed tool")
	}
}
