package battlecore

import (
	"fmt"
	"os"
	"path/filepath"
	"strings"
	"testing"
)

func TestHolyKingDual9C(t *testing.T) {
	root := os.Getenv("CN602_DUAL_9C_SET")
	if root == "" {
		t.Skip("set CN602_DUAL_9C_SET to the generated dual-attribute masters")
	}
	base := filepath.Join(root, "_local/control/server")
	catalog, err := LoadCombatCatalog(filepath.Join(base, "cn602-card-master/card.csv"), filepath.Join(base, "cn602-battle-master"))
	if err != nil {
		t.Fatal(err)
	}
	if err := catalog.ValidatePlayerFunctionCoverage(); err != nil {
		t.Fatal(err)
	}
	for index := 0; index < 60; index++ {
		job, variant := index/15, index%15/5
		id := 99873021 + index
		t.Run(fmt.Sprint(id), func(t *testing.T) {
			card := catalog.Cards[id]
			if err := catalog.ValidateMainCardPassives(card); err != nil {
				t.Fatal(err)
			}
			attributes := strings.Split(catalog.Skills[card.ArthurSkillID][0].Attribute, "_")
			if len(attributes) != 2 {
				t.Fatalf("expected two ordered attributes, got %v", attributes)
			}
			for arthur := 1; arthur <= 4; arthur++ {
				skill, _, err := catalog.CardSkill(id, arthur)
				if err != nil || skill.Cost != 9 || skill.Attribute != strings.Join(attributes, "_") {
					t.Fatalf("job %d card cost and attributes: %+v %v", arthur, skill, err)
				}
			}

			e, action := finalEngine(catalog, job*3, id, 40)
			for i := range e.enemies[:e.enemyCount] {
				e.enemies[i].Trance.State = 1
			}
			hits := func(rows []BattleResult) [2]int {
				var count [2]int
				for _, row := range rows {
					if row.Command == 60 && row.Args[2] < 0 && row.Args[8] == 0 {
						count[row.Args[0]-5]++
					}
				}
				return count
			}
			rows, err := e.executePlayerAction(action, map[string]int{action.skill.Attribute: 1})
			if err != nil {
				t.Fatal(err)
			}
			wantHits := [][2]int{{7, 7}, {7, 0}, {0, 0}}[variant]
			if job == 0 && variant == 2 {
				wantHits = [2]int{7, 0}
			}
			if got := hits(rows); got != wantHits {
				t.Fatalf("awakened skill hits %v, want %v", got, wantHits)
			}
			finalEqual(t, "registered blessing", len(e.players[0].BlessHolds), 1)
			finalEqual(t, "duration", e.players[0].BlessHolds[0].Remaining, 4)
			e.turnActions = append(e.turnActions,
				battleAction{memberType: 1, sphereSlot: 1, skill: action.skill},
				battleAction{memberType: 2, cardType: 2, skill: action.skill})
			rows, err = e.executeBlessHolds("ENEMY_ACTION_END", 22)
			if err != nil {
				t.Fatal(err)
			}
			finalEqual(t, "other player and Sphere excluded", finalHoldCount(rows), 0)
			e.turnActions = append(e.turnActions, battleAction{memberType: 1, cardType: 2})
			e.turn++
			e.tickBlessHolds()
			finalEqual(t, "missed trigger consumed a turn", e.players[0].BlessHolds[0].Remaining, 3)
			e.enemies[1].Trance.State = 2
			gauge := e.players[0].Burst
			rows, err = e.executeBlessHolds("ENEMY_ACTION_END", 22)
			if err != nil {
				t.Fatal(err)
			}
			finalEqual(t, "two own cards trigger once", finalHoldCount(rows), 1)
			if got := hits(rows); got != [2]int{7, 7} {
				t.Fatalf("blessing hits %v, want [7 7]", got)
			}
			finalEqual(t, "heated enemy gauge", e.enemies[1].Trance.Value, 600)
			finalEqual(t, "ordinary blessing sword gain", e.players[0].Burst-gauge, 30*boolInt(job != 1 || variant != 2))

			for _, slot := range []int{1, 2} {
				e, action := finalEngine(catalog, job*3, id, 1)
				owner := &e.players[0]
				owner.Deck[0], owner.Deck[slot-1] = owner.Deck[slot-1], owner.Deck[0]
				owner.Deck[0].CardType, owner.Deck[slot-1].CardType = 1, slot
				if _, err := e.executeMainCardPassives(owner); err != nil {
					t.Fatal(err)
				}
				for _, player := range e.players {
					finalEqual(t, "fixed physical limit", player.LimitAttack, 149999)
					finalEqual(t, "fixed magical limit", player.LimitMagic, 149999)
					for _, attr := range append(attributes, action.skill.Attribute) {
						_, rate := damageBoostTerms(player.Effects, attr, "MAGIC", 9)
						finalEqual(t, "either attribute applies once", rate, 80)
					}
					if job == 0 {
						boost := mod2Effect(t, player.Effects, "ATTR_DEF_DOWN_BOOST", "")
						finalEqual(t, "resistance reduction reinforcement", boost.Rate, 500)
					}
				}
				finalEqual(t, "independent passive cost", e.effectiveCardCost(owner, slot, 9), 9)
			}
		})
	}
}
