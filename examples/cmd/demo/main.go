package main

import (
	"fmt"
	"log"
	"os"
	"time"

	"example.org/featureflags/flags"
)

func main() {
	now := time.Now()
	client, err := flags.New("test", func() time.Time { return now })
	if err != nil {
		log.Fatal(err)
	}
	load := func(path string) {
		raw, err := os.ReadFile(path)
		if err != nil {
			log.Fatal(err)
		}
		if err := client.ApplyJSON(raw); err != nil {
			log.Fatal(err)
		}
	}
	show := func(t string) {
		r := client.Bool("checkout.new_flow", false)
		fmt.Printf("%-13s%t/%s/%d\n", t, r.Value, r.Source, r.Version)
	}

	show("до загрузки")
	load("testdata/v7.json")
	show("0 с")
	now = now.Add(59 * time.Second)
	show("59 с")
	now = now.Add(time.Second)
	show("60 с")
	now = now.Add(time.Second)
	load("testdata/v8.json")
	show("61 с")
}
