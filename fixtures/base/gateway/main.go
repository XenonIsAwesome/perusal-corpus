package main

import (
	"log"
	"net/http"
)

func main() {
	mux := routes(newStore())
	log.Println("listening on :8080")
	log.Fatal(http.ListenAndServe(":8080", mux))
}
