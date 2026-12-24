package main

import (
	"bytes"
	"crypto/sha256"
	"encoding/hex"
	"encoding/json"
	"errors"
	"fmt"
	"io"
	"net/http"
	"net/url"
	"os"
	"path/filepath"
	"regexp"
	"strings"
	"time"
)

const repo = "tsyecommercialdesigner-cloud/" + product
const runtimeName = "python-3.14.11-embed-amd64.zip"
const runtimeURL = "https://www.python.org/ftp/python/3.14.11/" + runtimeName
const proofName = "qualification.json"
const sums = "SHA256SUMS.txt"
const notice = "notice.json"
const index = "index.json"

var runtimePin = pin{12663205, "52b9775fe08eb7344068fb2ea161482cd78fdccbbe921603271cd60aaaec5964"}
var invalid = errors.New("发行身份或文件校验不符")
var offline = errors.New("发布核验尚未就绪或下载失败，请检查网络和代理")
var commit, run, attempt, proofHash, proofSize string

type pin struct {
	Size int    `json:"size"`
	Hash string `json:"sha256"`
}
type files map[string][]byte

func digest(b []byte) pin { return pin{len(b), fmt.Sprintf("%x", sha256.Sum256(b))} }
func bundleName() string  { return "seedance-maintenance-" + version + "-win_amd64.zip" }
func exeName() string     { return "Seedance-Setup-" + version + "-win_amd64.exe" }
func names() []string {
	return []string{index, notice, proofName, sums, bundleName(), runtimeName, exeName()}
}
func validHash(s string) bool {
	_, e := hex.DecodeString(s)
	return len(s) == 64 && e == nil && strings.ToLower(s) == s
}

type releaseIndex struct {
	Repository, Tag, Sha, Status, Platform, Entry string
	Run                                           int `json:"run_id"`
	Attempt                                       int
	Publish                                       int `json:"publish_run"`
	Release                                       int `json:"release_id"`
	PublishAttempt                                int `json:"publish_attempt"`
	Launcher, Notice, Proof                       pin
}

func decode(b []byte, v any) error {
	d := json.NewDecoder(bytes.NewReader(b))
	d.DisallowUnknownFields()
	if d.Decode(v) != nil || d.Decode(new(any)) != io.EOF {
		return invalid
	}
	return nil
}
func (r releaseIndex) valid(exe []byte, candidate bool) bool {
	published := r.Status == "published" && r.Publish > 0 && r.Publish != r.Run && r.PublishAttempt == 1
	if candidate {
		published = r.Status == "candidate" && r.Publish == 0 && r.PublishAttempt == 0 && r.Release == 1
	}
	return validVersion.MatchString(version) && regexp.MustCompile("^[a-f0-9]{40}$").MatchString(commit) && r.Repository == repo && r.Tag == "v"+version && r.Sha == commit && r.Platform == "win_amd64" && r.Entry == exeName() && r.Launcher == digest(exe) && published && r.Run > 0 && fmt.Sprint(r.Run) == run && r.Attempt == 1 && attempt == "1" && r.Release > 0 && r.Proof.Hash == proofHash && fmt.Sprint(r.Proof.Size) == proofSize && validHash(proofHash)
}
func redirect(req *http.Request, via []*http.Request) error {
	if len(via) == 0 || len(via) > 4 || req.URL.Scheme != "https" || req.URL.User != nil || via[0].URL.Host != "github.com" || req.URL.Host != "release-assets.githubusercontent.com" {
		return invalid
	}
	req.Header.Del("Authorization")
	req.Header.Del("Cookie")
	return nil
}
func download(target string, limit int) ([]byte, error) {
	u, e := url.Parse(target)
	if e != nil || u.Scheme != "https" || u.User != nil || !(strings.HasPrefix(target, "https://raw.githubusercontent.com/"+repo+"/main/releases/verification/v"+version+"/") || strings.HasPrefix(target, "https://github.com/"+repo+"/releases/download/v"+version+"/") || target == runtimeURL) {
		return nil, invalid
	}
	client := http.Client{Timeout: 3 * time.Minute, CheckRedirect: redirect}
	resp, e := client.Get(target)
	if e != nil {
		return nil, offline
	}
	defer resp.Body.Close()
	if resp.StatusCode != 200 {
		return nil, offline
	}
	b, e := io.ReadAll(io.LimitReader(resp.Body, int64(limit)+1))
	if e != nil || len(b) > limit {
		return nil, offline
	}
	return b, nil
}

type getter func(string, int) ([]byte, error)

func obtain(exe []byte, get getter) (files, error) { return acquire(exe, get, false) }
func acquire(exe []byte, get getter, candidate bool) (files, error) {
	f := files{exeName(): exe}
	base := "https://raw.githubusercontent.com/" + repo + "/main/releases/verification/v" + version + "/"
	assets := "https://github.com/" + repo + "/releases/download/v" + version + "/"
	var r releaseIndex
	b, e := get(base+index, 16384)
	if e != nil {
		return nil, offline
	}
	if decode(b, &r) != nil || !r.valid(exe, candidate) {
		return nil, invalid
	}
	f[index] = b
	load := func(name, target string, p pin, max int) error {
		if p.Size <= 0 || p.Size > max || !validHash(p.Hash) {
			return invalid
		}
		data, e := get(target, p.Size)
		if e != nil {
			return offline
		}
		if digest(data) != p {
			return invalid
		}
		f[name] = data
		return nil
	}
	if e = load(notice, base+notice, r.Notice, 4000000); e != nil {
		return nil, e
	}
	if e = load(proofName, assets+proofName, r.Proof, 4000000); e != nil {
		return nil, e
	}
	var n struct {
		Repository, Tag, Sha, Status string
		Run                          int `json:"run_id"`
		Attempt                      int
		Release                      int `json:"release_id"`
		Assets                       map[string]pin
	}
	var p struct {
		Repository, Tag, Sha, Version string
		Run                           int `json:"run_id"`
		Attempt                       int
		Files                         map[string]pin
	}
	if json.Unmarshal(f[notice], &n) != nil || json.Unmarshal(f[proofName], &p) != nil || p.Run != r.Run || n.Run != p.Run || p.Attempt != 1 || n.Attempt != 1 || n.Release != r.Release || n.Status != "published" || n.Tag != r.Tag || n.Sha != commit || n.Repository != repo || p.Repository != repo || p.Tag != r.Tag || p.Sha != commit || p.Version != version || len(n.Assets) != 5 || len(p.Files) != 4 || n.Assets[proofName] != r.Proof {
		return nil, invalid
	}
	if e = load(sums, assets+sums, p.Files[sums], 4000000); e != nil {
		return nil, e
	}
	lines := strings.Split(strings.TrimSpace(strings.ReplaceAll(string(f[sums]), "\r", "")), "\n")
	if len(lines) != 3 {
		return nil, invalid
	}
	for _, name := range []string{sums, bundleName(), "zhenzhen_seedancevideo_mcp-" + version + ".tar.gz", "zhenzhen_seedancevideo_mcp-" + version + "-py3-none-any.whl"} {
		ref := p.Files[name]
		if ref != n.Assets[name] || ref.Size <= 0 || !validHash(ref.Hash) {
			return nil, invalid
		}
		if name != sums {
			ok := false
			for _, line := range lines {
				if line == ref.Hash+"  "+name {
					ok = true
				}
			}
			if !ok {
				return nil, invalid
			}
		}
	}
	if e = load(bundleName(), assets+bundleName(), p.Files[bundleName()], 256<<20); e != nil {
		return nil, e
	}
	if e = load(runtimeName, runtimeURL, runtimePin, 16<<20); e != nil {
		return nil, e
	}
	return f, nil
}
func self() ([]byte, error) {
	path, e := os.Executable()
	if e != nil {
		return nil, invalid
	}
	return os.ReadFile(filepath.Clean(path))
}
