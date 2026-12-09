package battlecore

import (
	"fmt"
	"testing"
)

func TestSanqianSingerBlessingTwoCardGate(t *testing.T) {
	catalog := sanqianCatalog(t)
	for element := 0; element < 5; element++ {
		for _, level := range []int{1, 40, 80} {
			for count := 0; count <= 3; count++ {
				t.Run(fmt.Sprintf("element%d/L%d/cards%d", element, level, count), func(t *testing.T) {
					e, a := finalEngine(catalog, 9, 99873016+element, level)
					for i := range e.enemies[:e.enemyCount] {
						e.enemies[i].Trance.State = 1
					}
					if _, err := e.executePlayerAction(a, map[string]int{a.skill.Attribute: 1}); err != nil {
						t.Fatal(err)
					}
					finalEqual(t, "one-card cast still sets blessing", len(e.players[0].BlessHolds), 1)
					e.turnActions = nil
					for n := 0; n < count; n++ {
						// Zero-cost cards of unrelated attributes and kinds still count.
						e.turnActions = append(e.turnActions, battleAction{memberType: 1, cardType: n + 1,
							skill: CombatSkillDefinition{Attribute: "NEUTRAL", Kind: "DEFENSE"}})
					}
					e.turnActions = append(e.turnActions,
						battleAction{memberType: 1, sphereSlot: 1, skill: a.skill},
						battleAction{memberType: 2, cardType: 1, skill: a.skill},
						battleAction{memberType: 2, cardType: 2, skill: a.skill})
					if rows, err := e.executeBlessHolds("USER_ATTACK_END", 22); err != nil || finalHoldCount(rows) != 0 {
						t.Fatal("wrong blessing timing", err)
					}
					rows, err := e.executeBlessHolds("ENEMY_ACTION_END", 22)
					if err != nil {
						t.Fatal(err)
					}
					if _, err = encodeOptionalBattleResults(rows); err != nil {
						t.Fatal(err)
					}
					want := boolInt(count >= 2)
					finalEqual(t, "holder two-card gate", finalHoldCount(rows), want)
					for _, player := range e.players {
						finalEqual(t, "conditional blessing gauge", player.Burst, 30*want)
					}
					for turn := 0; turn < 4; turn++ {
						e.turn++
						e.tickBlessHolds()
					}
					finalEqual(t, "four turns expire even when gate unmet", len(e.players[0].BlessHolds), 0)
					if rows, err = e.executeBlessHolds("ENEMY_ACTION_END", 22); err != nil || finalHoldCount(rows) != 0 {
						t.Fatal("expired blessing fired", err)
					}
				})
			}
		}
	}
}

func TestSanqianRevisionFiveBranchesHeatAndDamage(t *testing.T) {
	catalog := sanqianCatalog(t)
	for _, job := range []int{0, 2} {
		for element := 0; element < 5; element++ {
			id := 99873001 + job*5 + element
			for _, level := range []int{1, 40, 80} {
				for _, matching := range []bool{false, true} {
					for _, states := range [][2]int{{0, 0}, {1, 1}, {3, 3}, {2, 2}, {1, 2}, {2, 3}} {
						for chain := 1; chain <= 4; chain++ {
							t.Run(fmt.Sprintf("%d/L%d/own%t/states%v/chain%d", id, level, matching, states, chain), func(t *testing.T) {
								e, a := finalEngine(catalog, job*3, id, level)
								e.players[0].BaseAttack, e.players[0].Attack = 11000, 11000
								e.players[0].BaseMagic, e.players[0].Magic = 23000, 23000
								if matching {
									e.turnActions = append(e.turnActions, battleAction{memberType: 1, cardType: 2, skill: a.skill})
								}
								// Ally cards and the owner's Sphere must not satisfy the two-card gate.
								e.turnActions = append(e.turnActions, battleAction{memberType: 2, cardType: 2, skill: a.skill}, battleAction{memberType: 1, sphereSlot: 1, skill: a.skill})
								heated := false
								for i, state := range states {
									e.enemies[i].Trance.State = state
									if state == 0 {
										e.enemies[i].Trance.Value = 0
									}
									heated = heated || state == 2
								}
								strong := matching && chain == 4
								wantBranch := boolInt(strong)
								if heated {
									wantBranch = 2 + boolInt(strong)
									if chain < 4 {
										wantBranch = 4
									}
								}
								chains := map[string]int{a.skill.Attribute: chain}
								skill, branch := e.selectCombatSkillBranchWithIndex(a, e.turnActions, chains)
								finalEqual(t, "native five-branch priority", branch, wantBranch)
								roles := catalog.SkillRoles[skill.FunctionID]
								finalEqual(t, "native effect slots", len(roles), 4+boolInt(strong))
								power := sanqianValue(450000, level) + 11000*20 + 23000*20*boolInt(strong)
								if job == 2 {
									power = sanqianValue(450000, level) + 23000*20 + 11000*20*boolInt(strong)
								}
								finalEqual(t, "display uses correct opposite stat", e.cardDisplayPower(&e.players[0], level, skill, roles), power)
								if e.enemies[0].Defense <= 0 || e.enemies[0].MDefense <= 0 {
									t.Fatal("piercing fixture requires nonzero physical and magic defense")
								}
								rows, err := e.executePlayerAction(a, chains)
								if err != nil {
									t.Fatal(err)
								}
								if _, err = encodeOptionalBattleResults(rows); err != nil {
									t.Fatal(err)
								}
								var hits, heat [2]int
								for _, row := range rows {
									if row.Command == 60 && row.Args[2] < 0 {
										if job == 0 {
											if got := int(row.Args[0]); got < 5 || got >= 5+e.enemyCount {
												t.Fatalf("mercenary area attack hit non-enemy member %d", got)
											}
										} else {
											finalEqual(t, "selected enemy only", int(row.Args[0]), 5)
										}
										wantDamage := power*chain + sanqianValue(1200000, level)
										gotDamage := int(-row.Args[2])
										if gotDamage != wantDamage && (job != 0 || gotDamage != wantDamage+power*chain/2) {
											t.Fatalf("piercing, chain, resistance or critical damage: got %d want %d", gotDamage, wantDamage)
										}
										hits[row.Args[0]-5]++
									}
									if row.Command == 205 {
										heat[row.Args[0]-5]++
									}
								}
								wantHits := 4 + 3*boolInt(strong)
								wantTargets := [2]int{wantHits, 0}
								if job == 0 {
									wantTargets[1] = wantHits
								}
								if hits != wantTargets {
									t.Fatalf("wrong damage targets/counts: %v", hits)
								}
								if job != 0 {
									finalEqual(t, "untargeted enemy HP", e.enemies[1].HP, 1000000000)
								} else if e.enemies[1].HP >= 1000000000 {
									t.Fatal("mercenary area attack must damage every living enemy")
								}
								for _, p := range e.players {
									finalEqual(t, "exclusive party gauge", p.Burst, 50*boolInt(!heated))
									finalEqual(t, "physical cap unchanged", p.LimitAttack, 99999)
									finalEqual(t, "magic cap unchanged", p.LimitMagic, 99999)
								}
								for i, state := range states {
									wantHeat, wantValue := 0, 800
									if state == 0 {
										wantValue = 0
									}
									if state == 2 {
										wantHeat, wantValue = 1, 600
									}
									finalEqual(t, "one heat change per heated enemy", heat[i], wantHeat)
									finalEqual(t, "heat reduction", e.enemies[i].Trance.Value, wantValue)
									resist := mod2Effect(t, e.enemies[i].Effects, "ATTR_DEF_DOWN", "")
									finalEqual(t, "resistance duration", resist.Remaining, 3)
									finalEqual(t, "resistance value", resist.Value, sanqianValue(1200000, level))
									if resist.Attribute != a.skill.Attribute || len(e.enemies[i].Effects) != 1 {
										t.Fatal("wrong resistance attribute or obsolete attack debuffs")
									}
								}
							})
						}
					}
				}
			}
			e, a := finalEngine(catalog, job*3, id, 80)
			e.enemies[0].Trance.State, e.enemies[1].HP = 1, 0
			_, branch := e.selectCombatSkillBranchWithIndex(a, e.turnActions, map[string]int{a.skill.Attribute: 4})
			finalEqual(t, "dead heated enemy ignored", branch, 0)
		}
	}
}
