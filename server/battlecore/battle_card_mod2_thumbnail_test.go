package battlecore

import (
	"fmt"
	"testing"
)

func TestCardMod2FinalThumbnailProducers(t *testing.T) {
	catalog := finalCatalog(t)
	functions := []string{"ATTACK_AA", "ATTR_DEF_DOWN", "PARAM_LIMIT_BREAK_FIXED", "COVERING", "ATTR_CUT_ATTACK", "BURST_GAUGE_QUICK_UP", "WEAKNESS", "ATTACK_AA", "PARAM_LIMIT_BREAK_FIXED", "REGENERATE_FIXED", "ATK_UP_BY_SELF_PARAM", "BURST_GAUGE_QUICK_UP"}
	engine := &BattleEngine{}
	// Zero source stats isolate the displayed point segment from battle bonuses.
	player := &battlePlayer{MemberType: 1}
	for family, start := range finalStarts {
		for element := 0; element < 5; element++ {
			t.Run(fmt.Sprint(start+element), func(t *testing.T) {
				card := catalog.Cards[start+element]
				variants := catalog.Skills[card.ArthurSkillID]
				for branch := range finalSlots[family] {
					skill := variants[branch]
					roles := catalog.SkillRoles[skill.FunctionID]
					if skill.DisplayRole < 1 || skill.DisplayRole > len(roles) || roles[skill.DisplayRole-1].Function != functions[family] {
						t.Fatalf("branch %d uses the wrong display producer", branch)
					}
					for level := 1; level <= 99; level++ {
						want := 0
						switch family {
						case 0, 7:
							want = finalG(329803, level)
						case 1:
							want = finalR(157560, level)
							if branch == 1 {
								want *= 5
							}
						case 2:
							want = finalR(41775, level) * (branch + 1)
						case 3:
							want = 90
						case 4:
							want = []int{10, 30, 50}[branch]
						case 5, 11:
							want = 20
						case 6:
							want = 120
						case 8:
							want = finalR(50000, level) * (1 + (branch & 1) + ((branch >> 1) & 1))
						case 9:
							want = finalR(10010, level)
							if branch%2 != 0 {
								want *= 2
							}
						case 10:
							want = 206 * level
						}
						finalEqual(t, fmt.Sprintf("branch %d level %d thumbnail", branch, level), engine.cardDisplayPower(player, level, skill, roles), want)
					}
				}
				if card.CallSkillID == 0 {
					return
				}
				call := catalog.Skills[card.CallSkillID][0]
				roles := catalog.SkillRoles[call.FunctionID]
				for level := 1; level <= 99; level++ {
					want := 0
					switch family {
					case 1:
						want = finalG(10180, level)
					case 3:
						want = 30
					case 5:
						want = 50119 + 563071*level/1000
					case 9:
						want = finalG(100000, level)
					case 10:
						want = finalG(27904, level)
					}
					finalEqual(t, fmt.Sprintf("CALL level %d thumbnail", level), engine.cardDisplayPower(player, level, call, roles), want)
				}
			})
		}
	}
}
