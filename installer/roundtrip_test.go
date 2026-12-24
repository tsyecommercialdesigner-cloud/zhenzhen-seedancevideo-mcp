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

func TestFinderEnvironment(t *testing.T) {
	for _, k := range []string{"GITHUB_TOKEN", "GH_TOKEN", "GIT_ASKPASS", "UV_PYTHON"} {
		t.Setenv(k, "never-inherit")
	}
	cmd := pythonFinder("uv.exe")
	if strings.Contains(strings.Join(cmd.Environ(), "\n"), "never-inherit") || !strings.Contains(strings.Join(cmd.Args, " "), "--offline --no-python-downloads") {
		t.Fatal("finder settings")
	}
}
func TestOperationIdentity(t *testing.T) {
	fixture(t)
	before, id := strings.Repeat("b", 40), strings.Repeat("f", 32)
	path := filepath.Join(t.TempDir(), id, "manifest.json")
	if create(path, js(map[string]string{"before": before, "after": commit, "id": id})) != nil {
		t.Fatal()
	}
	for _, tc := range []struct {
		sha, backup string
		ok          bool
	}{{before, id, true}, {commit, id, false}, {before, strings.Repeat("a", 32), false}} {
		out := js(map[string]string{"result": "ROLLBACK_OK", "commit": tc.sha, "backup": tc.backup})
		if matchesOperation([]string{"package-rollback", "--manifest", path}, out) != tc.ok || gitResult("rollback", []byte("ROLLBACK_OK "+tc.sha+" "+tc.backup), path) != tc.ok {
			t.Fatal(tc)
		}
	}
	old := operation{ID: id, Phase: "verified", Version: "0.1.3"}
	active := operation{ID: strings.Repeat("a", 32), Phase: "publishing", Version: "0.1.3"}
	for _, rows := range [][]operation{{old, active}, {active, old}} {
		best := prioritize(rows, active.ID)
		if len(best) != 1 || !best[0].Active || !best[0].allowed("4") || best[0].allowed("5") || len(prioritize(rows, strings.Repeat("c", 32))) != 0 {
			t.Fatal(best)
		}
	}
	active.Git = true
	active.Phase = "switching"
	if got := prioritize([]operation{old, active}, ""); len(got) != 1 || got[0].allowed("4") || !got[0].allowed("5") {
		t.Fatal(got)
	}
}

// This test binary stands in for the private interpreter only in synthetic packages.
func TestMain(m *testing.M) {
	if filepath.Base(os.Args[0]) == "python.exe" && os.Getenv("SEEDANCE_TEST_DRIVER") == "synthetic" {
		os.Exit(driver(os.Args[3:]))
	}
	os.Exit(m.Run())
}

func driver(a []string) int {
	if os.Getenv("GH_TOKEN") != "" || os.Getenv("GITHUB_TOKEN") != "" {
		return 2
	}
	root := os.Getenv("SEEDANCE_TEST_ROOT")
	version, commit = "1.2.3", strings.Repeat("a", 40)
	id := strings.Repeat("b", 32)
	before := strings.Repeat("c", 40)
	folder := filepath.Join(root, "ZhenzhenMaintenance", id)
	path := filepath.Join(folder, "manifest.json")
	pending := filepath.Join(root, "ZhenzhenSeedanceVideo", "runtime", "package.pending")
	if a[0] == "-c" {
		if a[1] != scanOperations || a[3] != commit || !present(path) {
			return 3
		}
		phase := "verified"
		if present(pending) {
			phase = "publishing"
		}
		fmt.Println(string(js([]operation{{ID: id, Path: path, Version: "0.1.3", Phase: phase}})))
		return 0
	}
	if a[0] == guestObserver {
		stage := map[string]string{"install": "install", "package-doctor": "upgrade", "package-upgrade": "upgrade", "package-resume": "continued", "package-rollback": "rollback"}[a[4]]
		if filepath.Base(a[1]) != stage {
			return 13
		}
		a = append([]string{"-m"}, a[3:]...)
	}
	if a[0] != "-m" || a[1] != "seedance_maintenance.cli" || a[3] != "--project-dir" || a[4] != filepath.Join(root, "MCP") {
		return 4
	}
	project := a[4]
	if a[2] == "package-verify" || a[2] == "install" || a[2] == "package-doctor" || a[2] == "package-upgrade" {
		if a[5] != "--materials" || !present(filepath.Join(a[6], notice)) || a[8] != "v"+version || a[10] != commit {
			return 5
		}
	}
	if a[2] == "package-upgrade" || a[2] == "package-resume" || a[2] == "package-rollback" {
		if a[len(a)-1] != "--hosts-stopped" {
			return 6
		}
	}
	switch a[2] {
	case "package-verify":
		fmt.Println("{\"result\":\"MATERIALS_OK\"}")
	case "install":
		if create(filepath.Join(project, "application.json"), js(map[string]string{"version": version})) != nil {
			return 7
		}
		fmt.Printf("{\"result\":\"INSTALL_OK\",\"commit\":\"%s\",\"version\":\"%s\"}", commit, version)
	case "package-doctor":
		fmt.Println("{\"action\":\"package-upgrade\",\"blockers\":[]}")
	case "package-upgrade":
		tool, _ := os.Getwd()
		if create(path, js(map[string]any{"id": id, "before": before, "after": commit, "root": project, "tool": tool, "route": map[string]any{"source": map[string]string{"version": "0.1.3"}}})) != nil || create(pending, []byte(id)) != nil {
			return 8
		}
		return 1
	case "package-resume", "package-rollback":
		if a[5] != "--manifest" || a[6] != path {
			return 9
		}
		result := "UPGRADE_OK"
		if a[2] == "package-rollback" {
			result = "ROLLBACK_OK"
			commit = before
			version = "0.1.3"
		} else if present(pending) {
			if os.Remove(pending) != nil {
				return 10
			}
		}
		if os.WriteFile(filepath.Join(project, "application.json"), js(map[string]string{"version": version}), 0600) != nil {
			return 11
		}
		fmt.Printf("{\"result\":\"%s\",\"backup\":\"%s\",\"commit\":\"%s\"}", result, id, commit)
	default:
		return 12
	}
	return 0
}

func archive(t *testing.T, f files) []byte {
	var buf bytes.Buffer
	z := zip.NewWriter(&buf)
	for n, b := range f {
		w, e := z.Create(n)
		if e != nil {
			t.Fatal(e)
		}
		if _, e = w.Write(b); e != nil {
			t.Fatal(e)
		}
	}
	if e := z.Close(); e != nil {
		t.Fatal(e)
	}
	return buf.Bytes()
}

func TestMemberRoundTrip(t *testing.T) {
	t.Run("published", func(t *testing.T) { roundTrip(t, false) })
	t.Run("candidate", func(t *testing.T) { roundTrip(t, true) })
}
func roundTrip(t *testing.T, candidate bool) {
	root := t.TempDir()
	t.Setenv("LOCALAPPDATA", root)
	t.Setenv("SEEDANCE_TEST_ROOT", root)
	t.Setenv("SEEDANCE_TEST_DRIVER", "synthetic")
	t.Setenv("GH_TOKEN", "sentinel")
	exe, e := self()
	if e != nil {
		t.Fatal(e)
	}
	runtime := files{"python.exe": exe, "python314._pth": []byte(pth), "python314.dll": []byte("dummy")}
	pinsByName := map[string]pin{}
	for k, b := range runtime {
		pinsByName[k] = digest(b)
	}
	tool := archive(t, files{"tool": []byte("dummy")})
	metadata := map[string]any{"Version": "1.2.3", "Commit": strings.Repeat("a", 40), "Format": "application-v2", "Platform": "win_amd64", "Inputs": map[string]any{"Runtime": map[string]string{"URL": runtimeURL}}, "Parts": map[string]pin{"tool": digest(tool)}, "Files": map[string]map[string]pin{"runtime": pinsByName, "tool": {"tool": digest([]byte("dummy"))}}}
	f := fixtureWith(t, exe, archive(t, runtime), archive(t, files{"application.json": js(metadata), "tool.zip": tool}))
	if candidate {
		var idx releaseIndex
		if decode(f[index], &idx) != nil {
			t.Fatal()
		}
		idx.Status = "candidate"
		idx.Publish = 0
		idx.PublishAttempt = 0
		idx.Release = 1
		var record map[string]any
		if decode(f[notice], &record) != nil {
			t.Fatal()
		}
		record["release_id"] = 1
		f[notice] = js(record)
		idx.Notice = digest(f[notice])
		f[index] = js(idx)
	}
	raw, e := pack(f)
	if e != nil {
		t.Fatal(e)
	}
	kit, receipt := filepath.Join(root, "pack.zip"), filepath.Join(root, "receipt.json")
	if create(kit, raw) != nil || create(receipt, js(pins(raw, f))) != nil {
		t.Fatal()
	}
	project := filepath.Join(root, "MCP")
	fixed := selection{work: filepath.Join(root, "work"), project: project}
	if candidate {
		ui := console{bufio.NewScanner(strings.NewReader("prepare\n")), &bytes.Buffer{}}
		if e := ui.rehearse(fixed, exe, digest(raw).Hash, kit); e != nil {
			t.Fatal(e)
		}
	}
	run := func(op, answers, want string) {
		var log bytes.Buffer
		ui := console{bufio.NewScanner(strings.NewReader(op + "\n" + project + "\nYES\n" + answers + "\n0\n")), &log}
		if candidate {
			if err := ui.rehearse(fixed, exe, digest(raw).Hash, kit); err != nil {
				fmt.Fprintln(&log, err)
			}
		} else {
			ui.run()
		}
		if !strings.Contains(log.String(), want) {
			t.Fatalf("%s %s", op, log.String())
		}
	}
	input := "1\n" + kit + "\n" + receipt + "\n"
	if candidate {
		input = ""
	}
	run("1", input, "操作完成")
	if os.WriteFile(filepath.Join(project, "application.json"), []byte("{\"version\":\"0.1.3\"}"), 0600) != nil {
		t.Fatal()
	}
	run("2", input+"STOP\n", "升级未通过")
	if os.Remove(kit) != nil || os.Remove(receipt) != nil {
		t.Fatal()
	}
	run("4", "1\nSTOP\n", "返回版本 1.2.3")
	run("4", "1\nSTOP\n", "返回版本 1.2.3")
	if os.Remove(filepath.Join(project, "application.json")) != nil {
		t.Fatal()
	}
	run("5", "1\nSTOP\n", "返回版本 0.1.3")
	if inspect(project) != "完整包 0.1.3" {
		t.Fatal()
	}
}
