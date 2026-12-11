package battlecore

import (
	"fmt"
	"testing"
)

func TestCardMod2RevisionAttackCostHeatAndChainBoundaries(t *testing.T) {
	catalog := finalCatalog(t)
	for _, family := range []int{0, 7} {
		for element := 0; element < 5; element++ {
			for _, level := range []int{1, 50, 99} {
				for _, total := range []int{14, 15, 16} {
					for _, states := range [][2]int{{0, 0}, {1, 1}, {3, 3}, {2, 2}, {1, 2}, {2, 3}} {
						t.Run(fmt.Sprintf("%d/%d/%d/%d/%v", family, element, level, total, states), func(t *testing.T) {
							previousDamage := 0
							for chain := 1; chain <= 4; chain++ {
								e, a := finalEngine(catalog, family, finalStarts[family]+element, level)
								e.players[0].CardCostDown[1] = 8
								e.turnActions = append(e.turnActions,
									battleAction{memberType: 1, cardType: 2, skill: CombatSkillDefinition{Cost: total - 9, Attribute: "NEUTRAL"}},
									battleAction{memberType: 1, sphereSlot: 1, skill: CombatSkillDefinition{Cost: 99, Attribute: a.skill.Attribute}})
								// Six matching cards from allies must no longer grant seven hits.
								for n := 0; n < 6; n++ {
									e.turnActions = append(e.turnActions, battleAction{memberType: 2, cardType: n + 1, skill: CombatSkillDefinition{Attribute: a.skill.Attribute}})
								}
								hot := false
								for i, state := range states {
									e.enemies[i].Trance.State = state
									if state == 0 {
										e.enemies[i].Trance.Value = 0
									}
									hot = hot || state == 2
								}
								chains := map[string]int{a.skill.Attribute: chain}
								skill, branch := e.selectCombatSkillBranchWithIndex(a, e.turnActions, chains)
								wantBranch, wantHits := 0, 4
								if total >= 15 {
									wantBranch, wantHits = 1, 7
								}
								if hot {
									wantBranch += 2
								}
								finalEqual(t, "cost/heat branch", branch, wantBranch)
								for _, role := range catalog.SkillRoles[skill.FunctionID] {
									if role.Function == "ATTACK_AA" {
										finalEqual(t, "chain rate", role.ChainRate, 100)
									}
								}
								rows, err := e.executePlayerAction(a, chains)
								if err != nil {
									t.Fatal(err)
								}
								var hits, heat [2]int
								firstDamage := 0
								for _, row := range rows {
									if row.Command == 60 && len(row.Args) > 2 && row.Args[0] >= 5 && row.Args[0] <= 6 && row.Args[2] < 0 {
										hits[row.Args[0]-5]++
										if firstDamage == 0 {
											firstDamage = -int(row.Args[2])
										}
									}
									if row.Command == 205 {
										heat[row.Args[0]-5]++
									}
								}
								if hits != [2]int{wantHits, wantHits} || firstDamage <= previousDamage {
									t.Fatalf("hits=%v damage=%d previous=%d", hits, firstDamage, previousDamage)
								}
								previousDamage = firstDamage
								for i, state := range states {
									wantHeat, wantValue := 0, 800
									if state == 0 {
										wantValue = 0
									}
									if state == 2 {
										wantHeat, wantValue = 1, 600
									}
									finalEqual(t, "heat notification", heat[i], wantHeat)
									finalEqual(t, "heat value", e.enemies[i].Trance.Value, wantValue)
									resist := mod2Effect(t, e.enemies[i].Effects, "ATTR_DEF_DOWN", "")
									finalEqual(t, "resistance", resist.Value, finalR(1200000, level))
									finalEqual(t, "resistance duration", resist.Remaining, 3)
								}
								gauge := 50
								if hot {
									gauge = 0
								}
								for _, player := range e.players {
									finalEqual(t, "exclusive gauge", player.Burst, gauge)
								}
							}
						})
					}
				}
			}
			e, a := finalEngine(catalog, family, finalStarts[family]+element, 99)
			e.enemies[0].Trance.State = 1
			e.enemies[1].HP = 0
			_, branch := e.selectCombatSkillBranchWithIndex(a, e.turnActions, map[string]int{a.skill.Attribute: 1})
			finalEqual(t, "dead hot enemy ignored", branch, 0)
		}
	}
}

func TestCardMod2RevisionResistanceBenefitsTheCurrentAttack(t *testing.T) {
	catalog := finalCatalog(t)
	for _, family := range []int{0, 7} {
		for element := 0; element < 5; element++ {
			var damage [2]int
			for sample := range damage {
				e, a := finalEngine(catalog, family, finalStarts[family]+element, 99)
				for i := 0; i < e.enemyCount; i++ {
					e.enemies[i].Trance.State = 0
				}
				original := catalog.SkillRoles[a.skill.FunctionID]
				if sample == 1 {
					filtered := make([]CombatSkillRole, 0, len(original))
					for _, role := range original {
						if role.Function != "ATTR_DEF_DOWN" {
							filtered = append(filtered, role)
						}
					}
					catalog.SkillRoles[a.skill.FunctionID] = filtered
				}
				rows, err := e.executePlayerAction(a, map[string]int{a.skill.Attribute: 1})
				catalog.SkillRoles[a.skill.FunctionID] = original
				if err != nil {
					t.Fatal(err)
				}
				for _, row := range rows {
					if row.Command == 60 && len(row.Args) > 2 && row.Args[0] == 5 && row.Args[2] < 0 {
						damage[sample] = -int(row.Args[2])
						break
					}
				}
			}
			if damage[0] <= damage[1] || damage[1] <= 0 {
				t.Fatalf("family %d element %d: with/without resistance %v", family, element, damage)
			}
		}
	}
}

func TestCardMod2RevisionTristanAnyCardTiersAndBlessing(t *testing.T) {
	catalog := finalCatalog(t)
	for element := 0; element < 5; element++ {
		for _, level := range []int{1, 50, 99} {
			for count := 1; count <= 4; count++ {
				e, a := finalEngine(catalog, 3, 10219006+element, level)
				for i := range e.enemies[:e.enemyCount] {
					e.enemies[i].Trance.State = 1
				}
				for n := 1; n < count; n++ {
					e.turnActions = append(e.turnActions, battleAction{memberType: 1, cardType: n + 1, skill: CombatSkillDefinition{Attribute: "NEUTRAL", Kind: "HEAL"}})
				}
				e.turnActions = append(e.turnActions,
					battleAction{memberType: 1, sphereSlot: 1, skill: CombatSkillDefinition{Attribute: a.skill.Attribute, Kind: "DEFENSE"}},
					battleAction{memberType: 2, cardType: 1, skill: CombatSkillDefinition{Attribute: a.skill.Attribute, Kind: "DEFENSE"}})
				if _, err := e.executePlayerAction(a, map[string]int{a.skill.Attribute: 1}); err != nil {
					t.Fatal(err)
				}
				rate := []int{15, 18, 21, 21}[count-1]
				for _, player := range e.players {
					finalEqual(t, "Tristan defense tier", player.Defense, 1000+506*level+100*rate)
					finalEqual(t, "Tristan magic defense tier", player.MDefense, 1000+506*level+100*rate)
				}
				if rows, err := e.executeBlessHolds("USER_ATTACK_END", 22); err != nil || finalHoldCount(rows) != 0 {
					t.Fatal("wrong blessing timing", err)
				}
				rows, err := e.executeBlessHolds("ENEMY_ACTION_END", 22)
				if err != nil {
					t.Fatal(err)
				}
				want := 0
				if count >= 2 {
					want = 1
				}
				finalEqual(t, "any-card blessing gate", finalHoldCount(rows), want)
				for _, player := range e.players {
					finalEqual(t, "blessing gauge", player.Burst, 30*want)
				}
				for n := 0; n < 4; n++ {
					e.turn++
					e.tickBlessHolds()
				}
				if rows, err := e.executeBlessHolds("ENEMY_ACTION_END", 22); err != nil || finalHoldCount(rows) != 0 {
					t.Fatal("expired Tristan blessing", err)
				}
			}
		}
	}
}

func TestCardMod2RevisionCountedBoostDurationAndIndependentUses(t *testing.T) {
	catalog := finalCatalog(t)
	for _, source := range []string{"Galahad", "GalahadToken", "Pellias"} {
		for element := 0; element < 5; element++ {
			family := 5
			if source == "Pellias" {
				family = 11
			}
			e, a := finalEngine(catalog, family, finalStarts[family]+element, 99)
			a.target, e.players[0].ArthurType = 1, 1
			if source == "GalahadToken" {
				a.target = 2
			}
			if _, err := e.executePlayerAction(a, map[string]int{a.skill.Attribute: 1}); err != nil {
				t.Fatal(err)
			}
			if source == "GalahadToken" {
				token := e.players[1].handSlotCard(23)
				skill, _, err := e.handCardSkill(&e.players[1], token)
				if err != nil {
					t.Fatal(err)
				}
				if _, err := e.executePlayerAction(battleAction{memberType: 2, cardType: 23, cardID: token.CardID, cardLevel: 99, skill: skill, target: 5}, map[string]int{skill.Attribute: 1}); err != nil {
					t.Fatal(err)
				}
			}
			for _, player := range e.players {
				for _, kind := range []string{"PHYSICS", "MAGIC"} {
					boost := countedDamageSnapshot(player.Effects, a.skill.Attribute, kind)
					if len(boost) != 1 || boost[0].Uses != 10 || boost[0].Remaining != 3 {
						t.Fatalf("%s player %d %s: %+v", source, player.MemberType, kind, boost)
					}
				}
			}
			player := &e.players[0]
			physics := countedDamageSnapshot(player.Effects, a.skill.Attribute, "PHYSICS")
			commitCountedDamage(player, physics, 7)
			finalEqual(t, "physical uses remaining", countedDamageSnapshot(player.Effects, a.skill.Attribute, "PHYSICS")[0].Uses, 3)
			finalEqual(t, "magic uses untouched", countedDamageSnapshot(player.Effects, a.skill.Attribute, "MAGIC")[0].Uses, 10)
			commitCountedDamage(player, countedDamageSnapshot(player.Effects, a.skill.Attribute, "PHYSICS"), 3)
			finalEqual(t, "physical exhausted", len(countedDamageSnapshot(player.Effects, a.skill.Attribute, "PHYSICS")), 0)
			for turn := 1; turn <= 3; turn++ {
				e.tickMemberPersistentEffects(nil, player)
				magic := countedDamageSnapshot(player.Effects, a.skill.Attribute, "MAGIC")
				if turn < 3 {
					finalEqual(t, "magic duration countdown", magic[0].Remaining, 3-turn)
				} else {
					finalEqual(t, "magic expired", len(magic), 0)
				}
			}
		}
	}
}
