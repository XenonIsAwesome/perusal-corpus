package main

import (
	"net/http"
	"net/http/httptest"
	"testing"
	"time"
)

func TestUnknownParcelIs404(t *testing.T) {
	rec := httptest.NewRecorder()
	routes(newStore()).ServeHTTP(rec, httptest.NewRequest("GET", "/parcels/nope", nil))
	if rec.Code != http.StatusNotFound {
		t.Fatalf("got %d", rec.Code)
	}
}
