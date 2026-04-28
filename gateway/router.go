package main

import (
	"encoding/json"
	"net/http"
	"strings"
	"sync"
)

type store struct {
	mu     sync.RWMutex
	states map[string]string
}

func newStore() *store {
	return &store{states: map[string]string{}}
}

func (s *store) get(id string) (string, bool) {
	s.mu.RLock()
	defer s.mu.RUnlock()
	state, ok := s.states[id]
	return state, ok
}

func routes(s *store) *http.ServeMux {
	mux := http.NewServeMux()
	mux.HandleFunc("/parcels/", func(w http.ResponseWriter, r *http.Request) {
		id := strings.TrimPrefix(r.URL.Path, "/parcels/")
		state, ok := s.get(id)
		if !ok {
			http.NotFound(w, r)
			return
		}
		w.Header().Set("Content-Type", "application/json")
		_ = json.NewEncoder(w).Encode(map[string]string{"id": id, "state": state})
	})
	return mux
}
