package main

import (
	"net/http"
	"net/http/httptest"
	"testing"
)

func TestUnknownParcelIs404(t *testing.T) {
	rec := httptest.NewRecorder()
	routes(newStore()).ServeHTTP(rec, httptest.NewRequest("GET", "/v2/parcels/nope", nil))
	if rec.Code != http.StatusNotFound {
		t.Fatalf("got %d", rec.Code)
	}
}
