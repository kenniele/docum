package flags_test

import (
	"fmt"
	"os"
	"strings"
	"sync"
	"sync/atomic"
	"testing"
	"time"

	"example.org/featureflags/flags"
)

const key = "checkout.new_flow"

func client(t *testing.T, elapsed *time.Duration) *flags.Client {
	t.Helper()
	c, err := flags.New("test", func() time.Time { return time.Time{}.Add(*elapsed) })
	if err != nil {
		t.Fatalf("New(test, clock) error = %v, want nil", err)
	}
	return c
}

func load(t *testing.T, c *flags.Client, name string) {
	t.Helper()
	raw, err := os.ReadFile("../testdata/" + name)
	if err != nil {
		t.Fatalf("ReadFile(%q) error = %v, want nil", name, err)
	}
	if err := c.ApplyJSON(raw); err != nil {
		t.Fatalf("ApplyJSON(%s) error = %v, want nil", raw, err)
	}
}

func check(t *testing.T, c *flags.Client, k string, fallback bool, want flags.Result) {
	t.Helper()
	if got := c.Bool(k, fallback); got != want {
		t.Errorf("Bool(%q, %t) = %+v, want %+v", k, fallback, got, want)
	}
}

func TestNew(t *testing.T) {
	for _, name := range []string{"", "dev", "TEST"} {
		if c, err := flags.New(name, time.Now); c != nil || err == nil {
			t.Errorf("New(%q, time.Now) = %v, %v, want nil, error", name, c, err)
		}
	}
	if c, err := flags.New("test", nil); c != nil || err == nil {
		t.Errorf("New(test, nil) = %v, %v, want nil, error", c, err)
	}
	c, err := flags.New("prod", time.Now)
	if err != nil {
		t.Fatalf("New(prod, time.Now) error = %v, want nil", err)
	}
	if err := c.ApplyJSON([]byte(`{"environment":"prod","version":0,"flags":{}}`)); err != nil {
		t.Fatalf("ApplyJSON(prod, 0, {}) error = %v, want nil", err)
	}
	if got := c.Status(); !got.HasSnapshot || got.Version != 0 || got.Age < 0 {
		t.Errorf("Status() = %+v, want present initial snapshot, version 0, age >= 0", got)
	}
}

func TestT03LocalReadAndRestart(t *testing.T) {
	var elapsed time.Duration
	c := client(t, &elapsed)
	if got := c.Status(); got != (flags.Status{}) {
		t.Errorf("Status() before loading = %+v, want empty", got)
	}
	check(t, c, key, false, flags.Result{Source: "default"})
	check(t, c, key, true, flags.Result{Value: true, Source: "default"})
	load(t, c, "v7.json")
	if got, want := c.Status(), (flags.Status{HasSnapshot: true, Version: 7}); got != want {
		t.Errorf("Status() just loaded = %+v, want %+v", got, want)
	}
	check(t, c, key, false, flags.Result{Value: true, Source: "snapshot", Version: 7})
	check(t, c, "unknown", false, flags.Result{Source: "default"})
	check(t, c, "unknown", true, flags.Result{Value: true, Source: "default"})
	check(t, client(t, &elapsed), key, false, flags.Result{Source: "default"})
}

func TestT04Expiry(t *testing.T) {
	var elapsed time.Duration
	c := client(t, &elapsed)
	load(t, c, "v7.json")
	for _, elapsed = range []time.Duration{59 * time.Second, time.Minute - time.Nanosecond} {
		check(t, c, key, false, flags.Result{Value: true, Source: "snapshot", Version: 7})
	}
	elapsed = time.Minute
	check(t, c, key, false, flags.Result{Source: "default"})
	check(t, c, key, true, flags.Result{Value: true, Source: "default"})
	if err := c.ApplyJSON([]byte(`{"environment":"test","version":6,"flags":{}}`)); err == nil {
		t.Error("ApplyJSON(version 6) after expiry = nil, want rollback error")
	}
	if got := c.Status(); got.Version != 7 || !got.HasSnapshot || got.Age != time.Minute {
		t.Errorf("Status() after expiry = %+v, want last version 7 with age 60 s", got)
	}
	elapsed = 61 * time.Second
	load(t, c, "v8.json")
	check(t, c, key, true, flags.Result{Source: "snapshot", Version: 8})
	if got := c.Status(); got.LastError != "" {
		t.Errorf("Status() after recovery = %+v, want no error", got)
	}
}

func TestT05RejectedSnapshots(t *testing.T) {
	var elapsed time.Duration
	c := client(t, &elapsed)
	load(t, c, "v7.json")
	elapsed = 50 * time.Second
	for _, raw := range []string{
		`{"environment":"test","version":6,"flags":{}}`,
		`{"environment":"prod","version":8,"flags":{}}`,
		`{"environment":`,
		`{"environment":"test","version":7,"flags":{"checkout.new_flow":false}}`,
	} {
		err := c.ApplyJSON([]byte(raw))
		if err == nil {
			t.Fatalf("ApplyJSON(%s) = nil, want error", raw)
		}
		want := flags.Status{HasSnapshot: true, Version: 7, Age: elapsed, LastError: err.Error()}
		if got := c.Status(); got != want || got.LastError == "" {
			t.Errorf("Status() after %s = %+v, want %+v", raw, got, want)
		}
	}
	elapsed = 59 * time.Second
	check(t, c, key, false, flags.Result{Value: true, Source: "snapshot", Version: 7})
	elapsed = time.Minute
	check(t, c, key, false, flags.Result{Source: "default"})
}

func TestT06ConfirmationAndRecovery(t *testing.T) {
	var elapsed time.Duration
	c := client(t, &elapsed)
	load(t, c, "v7.json")
	elapsed = 50 * time.Second
	load(t, c, "v7.json")
	elapsed = 60 * time.Second
	check(t, c, key, false, flags.Result{Value: true, Source: "snapshot", Version: 7})
	elapsed = 110 * time.Second
	check(t, c, key, false, flags.Result{Source: "default"})
	elapsed = 111 * time.Second
	load(t, c, "v8.json")
	check(t, c, key, false, flags.Result{Source: "snapshot", Version: 8})
}

func TestT09ConcurrentSnapshots(t *testing.T) {
	var elapsed time.Duration
	c := client(t, &elapsed)
	load(t, c, "v7.json")
	elapsed = 3 * time.Second
	var version atomic.Int64
	version.Store(7)
	var wg sync.WaitGroup
	start := make(chan struct{})
	for range 8 {
		wg.Add(1)
		go func() {
			defer wg.Done()
			<-start
			for range 200 {
				v := version.Add(1)
				raw := fmt.Sprintf(`{"environment":"test","version":%d,"flags":{"checkout.new_flow":%t}}`, v, v%2 == 1)
				// Пока декодировался ответ, другой поток мог опубликовать более новую версию.
				err := c.ApplyJSON([]byte(raw))
				if got := c.Status(); got.Version < v || (err != nil && got.Version == v) || got.Age != 0 {
					t.Errorf("ApplyJSON(v%d) error = %v, Status() = %+v, want v%d or newer, age 0", v, err, got, v)
					return
				}
				got := c.Bool(key, false)
				if got.Version < v || got.Source != "snapshot" || got.Value != (got.Version%2 == 1) {
					t.Errorf("Bool(%q, false) = %+v, want snapshot >= v%d, true for odd versions", key, got, v)
					return
				}
			}
		}()
	}
	close(start)
	wg.Wait()
	elapsed += 4 * time.Second
	if err := c.ApplyJSON(nil); err == nil {
		t.Error("ApplyJSON(nil) = nil, want error")
	}
	if got := c.Status(); got.LastError == "" || got.Age != 4*time.Second || got.Version != version.Load() {
		t.Errorf("Status() = %+v, want error, age 4 s, version %d", got, version.Load())
	}
}

func TestFullReplacementAndReorderedConfirmation(t *testing.T) {
	var elapsed time.Duration
	c := client(t, &elapsed)
	load(t, c, "v7.json")
	apply := func(raw string) {
		t.Helper()
		if err := c.ApplyJSON([]byte(raw)); err != nil {
			t.Fatalf("ApplyJSON(%s) = %v, want nil", raw, err)
		}
	}
	apply(`{"environment":"test","version":12,"flags":{"a":false,"b-c_1":true}}`)
	check(t, c, key, false, flags.Result{Source: "default"})
	check(t, c, "a", true, flags.Result{Source: "snapshot", Version: 12})
	elapsed = 70 * time.Second
	if err := c.ApplyJSON([]byte(`{"environment":"test","version":12,"flags":{"a":false,"x":true}}`)); err == nil {
		t.Error("ApplyJSON(v12, changed key) = nil, want collision error")
	}
	apply(`{"flags":{"b-c_1":true,"a":false},"version":12,"environment":"test"}`)
	if got, want := c.Status(), (flags.Status{HasSnapshot: true, Version: 12}); got != want {
		t.Errorf("Status() after confirmation = %+v, want %+v", got, want)
	}
	check(t, c, "b-c_1", false, flags.Result{Value: true, Source: "snapshot", Version: 12})
	apply(`{"environment":"test","version":13,"flags":{}}`)
	check(t, c, "b-c_1", false, flags.Result{Source: "default"})
	long := strings.Repeat("a", 64)
	apply(`{"environment":"test","version":9223372036854775807,"flags":{"` + long + `":true}}`)
	check(t, c, long, false, flags.Result{Value: true, Source: "snapshot", Version: 9223372036854775807})
}

func TestInvalidJSON(t *testing.T) {
	const valid = `{"environment":"test","version":8,"flags":{}}`
	cases := map[string]string{
		"empty":             "",
		"array":             "[]",
		"null":              "null",
		"invalid_utf8":      strings.Replace(valid, "test", "\xff", 1),
		"trailing_value":    valid + ` null`,
		"trailing_garbage":  valid + `x`,
		"unknown_field":     `{"environment":"test","version":8,"flags":{},"new":1}`,
		"wrong_case":        `{"environment":"test","Version":8,"flags":{}}`,
		"missing_env":       `{"version":8,"flags":{}}`,
		"missing_flags":     `{"environment":"test","version":8}`,
		"missing_version":   `{"environment":"test","flags":{}}`,
		"duplicate_env":     `{"environment":"test","environment":"test","version":8,"flags":{}}`,
		"duplicate_version": `{"environment":"test","version":8,"vers\u0069on":8,"flags":{}}`,
		"duplicate_flags":   `{"environment":"test","version":8,"flags":{},"flags":{}}`,
	}
	for _, v := range []string{"null", "-1", "1.5", "8.0", "1e2", `"8"`, "9223372036854775808", "false"} {
		cases["version_"+v] = strings.Replace(valid, "8", v, 1)
	}
	for _, v := range []string{"null", "[]", "false", `{"a":null}`, `{"a":"true"}`, `{"a":1}`,
		`{"a":true,"a":false}`, `{"a":true,"\u0061":true}`, `{"a":true,"Invalid":false}`,
		`{"":true}`, `{"я":true}`, `{"1a":true}`, `{"_a":true}`, `{"a b":true}`, `{"` + strings.Repeat("a", 65) + `":true}`} {
		cases["flags_"+v] = strings.Replace(valid, "{}", v, 1)
	}
	for name, raw := range cases {
		t.Run(name, func(t *testing.T) {
			var elapsed time.Duration
			c := client(t, &elapsed)
			if err := c.ApplyJSON([]byte(raw)); err == nil {
				t.Errorf("ApplyJSON(%q) = nil, want error", raw)
			}
			if got := c.Status(); got.HasSnapshot || got.LastError == "" {
				t.Errorf("Status() after %q = %+v, want empty cache with error", raw, got)
			}
			load(t, c, "v7.json")
			elapsed = 50 * time.Second
			if err := c.ApplyJSON([]byte(raw)); err == nil {
				t.Errorf("ApplyJSON(%q) on version 7 = nil, want error", raw)
			}
			check(t, c, key, false, flags.Result{Value: true, Source: "snapshot", Version: 7})
			if got := c.Status(); got.Age != elapsed || got.LastError == "" {
				t.Errorf("Status() after %q = %+v, want age 50 s and error", raw, got)
			}
		})
	}
}
