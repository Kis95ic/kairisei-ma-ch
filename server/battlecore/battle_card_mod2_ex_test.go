package battlecore

import (
	"fmt"
	"testing"
)

func TestCardMod2FinalEXLoveTiersAndEffects(t *testing.T) {
	catalog := finalCatalog(t)
	if err := catalog.ValidateCardSupportFunctionCoverage(); err != nil {
		t.Fatal(err)
	}
	for family, start := range finalStarts {
		function := "ATK_BREAK_BOOST"
		switch family {
		case 0, 1, 2:
			function = "DEF_UP_BOOST"
		case 3, 4, 8:
			function = "DAMAGE_BOOST"
		case 5, 6, 7:
			function = "ATK_UP_BOOST"
		}
		for element := 0; element < 5; element++ {
			for _, level := range []int{1, 99} {
				for _, love := range []int{0, 2499, 2500, 4999, 5000, 9999, 10000, 10001} {
					t.Run(fmt.Sprintf("%d/level%d/love%d", start+element, level, love), func(t *testing.T) {
						e, a := finalEngine(catalog, family, start+element, level)
						// Isolate support-deck startup from the independent main-card passives.
						for i := range e.players {
							for j := range e.players[i].Deck {
								e.players[i].Deck[j] = BattleCard{}
							}
							for j := range e.players[i].SupportDeck {
								e.players[i].SupportDeck[j] = BattleCard{}
							}
							e.players[i].Effects = nil
						}
						owner := &e.players[0]
						owner.SupportDeck[0] = BattleCard{CardID: start + element, CardType: 11, Level: level, Love: love}
						rows, err := e.executePlayerSupportPassives()
						if err != nil {
							t.Fatal(err)
						}
						if _, err := encodeOptionalBattleResults(rows); err != nil {
							t.Fatal(err)
						}
						rate := 0
						if love >= 10000 {
							rate = 370
							if function == "DAMAGE_BOOST" {
								rate = 270
							}
						} else if love >= 5000 {
							rate = 260
							if function == "DAMAGE_BOOST" {
								rate = 180
							}
						} else if love >= 2500 {
							rate = 200
							if function == "DAMAGE_BOOST" {
								rate = 140
							}
						}
						count := 2
						if function == "DAMAGE_BOOST" {
							count = 1
						}
						if rate == 0 {
							count = 0
						}
						finalEqual(t, "EX effect count", len(owner.Effects), count)
						for _, effect := range owner.Effects {
							if effect.Function != function || effect.Attribute != a.skill.Attribute || effect.ListType != 1 {
								t.Fatalf("unexpected EX effect: %+v", effect)
							}
							finalEqual(t, "EX applied rate", effect.Rate, rate)
						}
						for i := 1; i < len(e.players); i++ {
							finalEqual(t, "EX remains owner-only", len(e.players[i].Effects), 0)
						}
						if function == "DAMAGE_BOOST" {
							for _, kind := range []string{"PHYSICS", "MAGIC"} {
								_, got := damageBoostTerms(owner.Effects, a.skill.Attribute, kind, 9)
								finalEqual(t, "EX damage rate", got, rate)
								_, other := damageBoostTerms(owner.Effects, "NEUTRAL", kind, 9)
								finalEqual(t, "EX unrelated element", other, 0)
							}
						} else {
							params := []string{"ATK", "INT"}
							if function == "DEF_UP_BOOST" {
								params = []string{"DEF", "MDEF"}
							}
							for _, param := range params {
								finalEqual(t, "EX boosted value", sphereSupportBoostedValue(owner.Effects, function, a.skill.Attribute, param, 1000), 1000+rate)
								finalEqual(t, "EX unrelated element", sphereSupportBoostedValue(owner.Effects, function, "NEUTRAL", param, 1000), 1000)
							}
						}
					})
				}
			}
		}
	}
}
