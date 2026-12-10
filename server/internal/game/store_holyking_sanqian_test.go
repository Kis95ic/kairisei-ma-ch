package game

import (
	"encoding/json"
	"os"
	"path/filepath"
	"testing"

	"kairisei.local/server/internal/gamestate"
)

func TestHolyKingDeckFamilies(t *testing.T) {
	root := os.Getenv("CN602_DUAL_9C_SET")
	if root == "" {
		t.Skip("set CN602_DUAL_9C_SET to generated Holy King masters")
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
		{"support Sanqian same job", nil, []int{99873001, 99873002}, true},
		{"support different jobs", nil, []int{99873001, 99873006, 99873011, 99873016}, true},
		{"main support same job", []int{99873001}, []int{99873002}, true},
		{"main support different jobs", []int{99873001}, []int{99873006}, true},
		{"support dual same job", nil, []int{99873021, 99873022, 99873023}, true},
		{"support mixed series", nil, []int{99873006, 99873046, 99873047}, true},
		{"main dual same combination", []int{99873021, 99873036}, nil, false},
		{"main and support same combination across jobs", []int{99873021}, []int{99873036}, true},
		{"duplicate Sanqian in support", nil, []int{99873001, 99873001}, false},
		{"duplicate dual in support", nil, []int{99873021, 99873021}, false},
		{"duplicate dual in main and support", []int{99873021}, []int{99873021}, false},
	} {
		t.Run(tc.name, func(t *testing.T) {
			owned := map[int64]int{}
			deck := DeckInfo{}
			var uniqueID int64
			for _, id := range tc.main {
				uniqueID++
				owned[uniqueID] = id
				deck.CardUniqueIDs = append(deck.CardUniqueIDs, uniqueID)
			}
			for _, id := range tc.support {
				uniqueID++
				owned[uniqueID] = id
				deck.SupportCardUniqueIDs = append(deck.SupportCardUniqueIDs, uniqueID)
			}
			if err := account.validateDeckFamilies(deck, owned, 0, 0); (err == nil) != tc.valid {
				t.Fatalf("valid=%t, error=%v", tc.valid, err)
			}
		})
	}
}
