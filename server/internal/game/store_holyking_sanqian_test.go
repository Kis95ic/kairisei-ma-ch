package game

import (
	"encoding/json"
	"os"
	"path/filepath"
	"testing"

	"kairisei.local/server/internal/gamestate"
)

func TestSanqianDeckFamilies(t *testing.T) {
	root := os.Getenv("CN602_SANQIAN_SET")
	if root == "" {
		t.Skip("set CN602_SANQIAN_SET to generated Holy King masters")
	}
	raw, err := os.ReadFile(filepath.Join(root, "resource-set.json"))
	if err != nil {
		t.Fatal(err)
	}
	var manifest struct {
		Entrypoints map[string]string `json:"entrypoints"`
	}
	if err = json.Unmarshal(raw, &manifest); err != nil {
		t.Fatal(err)
	}
	raw, err = os.ReadFile(filepath.Join(root, manifest.Entrypoints["cn-card-master"]))
	if err != nil {
		t.Fatal(err)
	}
	var master struct {
		CardTemplates []gamestate.Card `json:"card_templates"`
	}
	if err = json.Unmarshal(raw, &master); err != nil {
		t.Fatal(err)
	}
	account := &Account{cardDefinitions: map[int]gamestate.Card{}}
	for _, card := range master.CardTemplates {
		account.cardDefinitions[card.CardID] = card
	}
	for _, tc := range []struct {
		name          string
		main, support []int
		valid         bool
	}{
		{"one new card", []int{99873001}, nil, true},
		{"main across jobs", []int{99873001, 99873016}, nil, false},
		{"main across elements", []int{99873001, 99873002}, nil, false},
		{"old blessing independent", []int{99873001, 99973004}, nil, true},
		{"support same job", nil, []int{99873001, 99873002}, false},
		{"support different jobs", nil, []int{99873001, 99873006, 99873011, 99873016}, true},
		{"main support same job", []int{99873001}, []int{99873002}, false},
		{"main support different jobs", []int{99873001}, []int{99873006}, true},
	} {
		t.Run(tc.name, func(t *testing.T) {
			owned := map[int64]int{}
			deck := DeckInfo{}
			for _, id := range tc.main {
				owned[int64(id)] = id
				deck.CardUniqueIDs = append(deck.CardUniqueIDs, int64(id))
			}
			for _, id := range tc.support {
				owned[int64(id)] = id
				deck.SupportCardUniqueIDs = append(deck.SupportCardUniqueIDs, int64(id))
			}
			if err := account.validateDeckFamilies(deck, owned, 0, 0); (err == nil) != tc.valid {
				t.Fatalf("valid=%t, error=%v", tc.valid, err)
			}
		})
	}
}
