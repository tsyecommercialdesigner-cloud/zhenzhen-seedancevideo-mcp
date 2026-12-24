package main

import (
	"encoding/json"
	"os"
	"os/exec"
	"path/filepath"
	"regexp"
	"sort"
)

var backupID = regexp.MustCompile("^[0-9a-f]{32}$")

type operation struct {
	ID, Path, Version, Phase, Action string
	Git, Active                      bool
}

func (o operation) allowed(op string) bool {
	if op == "5" {
		return o.Git || o.Phase == "installed" || o.Phase == "verified" || o.Phase == "restoring" || o.Phase == "restored"
	}
	return op == "4" && !o.Git && o.Phase != "restored" && o.Phase != "restoring"
}

// Read the original sealed journal with the verified private interpreter.
// The maintenance CLI still owns admission, locking and any writes.
const scanOperations = `
import json,sys
from pathlib import Path
from seedance_maintenance import maintenance_state as state,recovery
rows=[]
for path in state.home().glob("*/manifest.json"):
    try:
        r=state.read_sealed(path)
        if Path(r["root"])!=Path(sys.argv[1]) or r["after"]!=sys.argv[2]: continue
        phase=recovery.phase(path.parent)
        v=r["route"]["source"]["version"] if "route" in r else r["version"]
        rows.append(dict(id=r["id"],path=str(path),version=v,phase=phase,git="route" not in r))
    except Exception:
        continue
print(json.dumps(rows))
`

func operations(s selection) []operation {
	cmd := exec.Command(filepath.Join(toolPath(s), "python.exe"), "-I", "-B", "-c", scanOperations, s.project, commit)
	cmd.Env = safeEnv()
	cmd.Dir = toolPath(s)
	b, e := cmd.Output()
	var rows []operation
	if e != nil || json.Unmarshal(b, &rows) != nil {
		return nil
	}
	pending, e := os.ReadFile(filepath.Join(os.Getenv("LOCALAPPDATA"), "ZhenzhenSeedanceVideo", "runtime", "package.pending"))
	if e != nil && !os.IsNotExist(e) || e == nil && !backupID.Match(pending) {
		return nil
	}
	return prioritize(rows, string(pending))
}

func prioritize(rows []operation, pending string) []operation {
	out := []operation{}
	for _, o := range rows {
		if !backupID.MatchString(o.ID) || !validVersion.MatchString(o.Version) || pending != "" && o.ID != pending {
			continue
		}
		switch o.Phase {
		case "prepared", "moving", "publishing", "switching", "installed", "restoring":
			o.Active = true
		case "verified", "restored":
			o.Active = pending == o.ID
		default:
			continue
		}
		o.Action = "5 回滚"
		if o.allowed("4") {
			o.Action = "4 续办"
			if o.allowed("5") {
				o.Action += " / 5 回滚"
			}
		}
		if o.Active {
			o.Action = "中断操作 " + o.Action
		}
		out = append(out, o)
	}
	sort.SliceStable(out, func(i, j int) bool { return out[i].Active && !out[j].Active })
	if len(out) > 0 && out[0].Active {
		for len(out) > 0 && !out[len(out)-1].Active {
			out = out[:len(out)-1]
		}
	}
	return out
}
