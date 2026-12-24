package main

import (
	"archive/zip"
	"bytes"
	"encoding/json"
	"errors"
	"fmt"
	"io"
	"io/fs"
	"os"
	"path/filepath"
	"strings"
)

const kitName = "Seedance-personal-v1.zip"
const pth = "python314.zip\n.\nLib/site-packages\nLib/site-packages/win32\nLib/site-packages/win32/lib\n"

type receipt struct{ Kit, Launcher, Index, Notice pin }

func unpack(b []byte, limit int) (files, error) {
	z, e := zip.NewReader(bytes.NewReader(b), int64(len(b)))
	if e != nil || len(z.File) == 0 || len(z.File) > 3000 {
		return nil, invalid
	}
	out := files{}
	seen := map[string]bool{}
	for _, f := range z.File {
		name := f.Name
		key := strings.ToLower(name)
		if !fs.ValidPath(name) || !filepath.IsLocal(name) || strings.ContainsAny(name, "\\:*?\"<>|") || !f.Mode().IsRegular() || seen[key] || f.UncompressedSize64 > uint64(limit) {
			return nil, invalid
		}
		for _, part := range strings.Split(name, "/") {
			if strings.TrimRight(part, " .") != part {
				return nil, invalid
			}
		}
		seen[key] = true
		r, e := f.Open()
		if e != nil {
			return nil, invalid
		}
		data, e := io.ReadAll(io.LimitReader(r, int64(f.UncompressedSize64)+1))
		r.Close()
		if e != nil || len(data) != int(f.UncompressedSize64) {
			return nil, invalid
		}
		out[name] = data
		limit -= len(data)
	}
	for name := range seen {
		for i, v := range name {
			if v == '/' && seen[name[:i]] {
				return nil, invalid
			}
		}
	}
	return out, nil
}
func create(path string, data []byte) error {
	if !plain(path) {
		return invalid
	}
	if err := os.MkdirAll(filepath.Dir(path), 0700); err != nil {
		return err
	}
	h, e := os.OpenFile(path, os.O_CREATE|os.O_EXCL|os.O_WRONLY, 0600)
	if e != nil {
		return e
	}
	_, e = h.Write(data)
	end := h.Close()
	if e != nil || end != nil {
		os.Remove(path)
		return invalid
	}
	return nil
}
func toolFiles(f files) (files, error) {
	bundle, e := unpack(f[bundleName()], 512<<20)
	if e != nil {
		return nil, e
	}
	var meta struct {
		Version, Commit, Platform, Format string
		Files                             map[string]map[string]pin
		Parts                             map[string]pin
		Inputs                            struct{ Runtime struct{ URL string } }
	}
	if json.Unmarshal(bundle["application.json"], &meta) != nil || meta.Version != version || meta.Commit != commit || meta.Platform != "win_amd64" || meta.Format != "application-v2" || meta.Inputs.Runtime.URL != runtimeURL || digest(bundle["tool.zip"]) != meta.Parts["tool"] || digest(f[runtimeName]) != runtimePin {
		return nil, invalid
	}
	result := files{}
	for role, raw := range map[string][]byte{"runtime": f[runtimeName], "tool": bundle["tool.zip"]} {
		part, e := unpack(raw, 256<<20)
		if e != nil || len(part) != len(meta.Files[role]) {
			return nil, invalid
		}
		for n, data := range part {
			if role == "runtime" && n == "python314._pth" {
				data = []byte(pth)
			}
			if digest(data) != meta.Files[role][n] || result[n] != nil {
				return nil, invalid
			}
			result[n] = data
		}
	}
	for _, key := range []string{"python.exe", "python314._pth", "python314.dll"} {
		if len(result[key]) == 0 {
			return nil, invalid
		}
	}
	return result, nil
}
func pack(f files) ([]byte, error) {
	var buf bytes.Buffer
	z := zip.NewWriter(&buf)
	for _, name := range names() {
		w, e := z.CreateHeader(&zip.FileHeader{Name: name, Method: zip.Store})
		if e != nil {
			return nil, e
		}
		if _, e = w.Write(f[name]); e != nil {
			return nil, e
		}
	}
	if e := z.Close(); e != nil {
		return nil, e
	}
	return buf.Bytes(), nil
}
func pins(data []byte, f files) receipt {
	return receipt{digest(data), digest(f[exeName()]), digest(f[index]), digest(f[notice])}
}
func local(data, exe []byte, r receipt) (files, error) {
	if r.Kit != digest(data) || r.Launcher != digest(exe) {
		return nil, invalid
	}
	f, e := unpack(data, 512<<20)
	if e != nil || len(f) != len(names()) || r != pins(data, f) {
		return nil, invalid
	}
	return obtain(exe, func(target string, limit int) ([]byte, error) {
		b, ok := f[filepath.Base(target)]
		if !ok || len(b) > limit {
			return nil, invalid
		}
		return b, nil
	})
}
func (ui console) receiptPath() string {
	def := filepath.Join(os.Getenv("LOCALAPPDATA"), "SeedanceVerification", "v"+version+".json")
	path := ui.ask("独立核验凭据路径（回车使用 " + def + "）：")
	if path == "" {
		return def
	}
	return path
}
func (ui console) materials(s selection, exe []byte) (files, bool, error) {
	path := filepath.Join(s.work, kitName)
	me, _ := os.Executable()
	near := filepath.Join(filepath.Dir(me), kitName)
	if present(near) {
		path = near
	}
	if s.op != "3" {
		fmt.Fprintln(ui.out, "已有个人包默认位置：", path)
		answer := ui.ask("1 使用本地包（断网） 2 联网准备 其他取消：")
		if answer == "1" {
			if p := ui.ask("个人包绝对路径（回车默认）："); p != "" {
				path = p
			}
			rp := ui.receiptPath()
			if !plain(path) || !plain(rp) {
				return nil, false, invalid
			}
			raw, e := small(rp)
			var rec receipt
			if e != nil || decode(raw, &rec) != nil || rec.Kit.Size > 512<<20 {
				return nil, false, invalid
			}
			info, e := os.Stat(path)
			if e != nil || info.Size() != int64(rec.Kit.Size) {
				return nil, false, invalid
			}
			data, e := os.ReadFile(path)
			if e != nil {
				return nil, false, invalid
			}
			f, e := local(data, exe, rec)
			return f, false, e
		}
		if answer != "2" {
			return nil, false, errors.New("已取消")
		}
	}
	if present(path) {
		return nil, false, errors.New("已存在个人包，请选择离线复验或保留原件")
	}
	f, e := obtain(exe, download)
	return f, true, e
}
func (ui console) saveKit(s selection, f files) error {
	data, e := pack(f)
	if e != nil {
		return invalid
	}
	r := pins(data, f)
	if _, e = local(data, f[exeName()], r); e != nil {
		return e
	}
	b, _ := json.MarshalIndent(r, "", "  ")
	path := filepath.Join(s.work, kitName)
	rp := ui.receiptPath()
	if !plain(rp) || strings.EqualFold(filepath.Dir(rp), s.work) || inside(s.project, rp) || inside(s.work, rp) {
		return invalid
	}
	if create(rp, b) != nil {
		return errors.New("无法独立保存核验凭据")
	}
	if create(path, data) != nil {
		return errors.New("未生成个人包，请保留已有文件并重新确认空间和凭据路径")
	}
	fmt.Fprintf(ui.out, "已生成 v%s win_amd64 %s\nSHA-256 %s\n核验凭据 %s。仅限本人使用，请独立保存。\n", version, path, r.Kit.Hash, rp)
	return nil
}
func inside(root, p string) bool {
	rel, e := filepath.Rel(root, p)
	return e == nil && filepath.IsLocal(rel)
}
