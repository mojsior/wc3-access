"""Objectives whose place the map's script does not tell by itself (questscript), picked by hand
and checked in the virtual game (tools/sim): an objective's name in the script -> the names of
the areas and units to go to (or a ref, see questscript). "udg_Quest#2" is the second objective
of a quest whose objectives have no names. Used only in a map whose script has all of them (and the
third, where given: the two versions of a mission can differ)."""

HOUSES = " ".join("type:ncb" + c for c in "0123456789ab")       # Stratholme's

FIXES = [
    # Prologue
    ("udg_QuestRescueReqFind", "player:8", "gg_rct_RescueArea01"),
    # Human
    ("udg_RequirementVillageTravel", "gg_rct_TownCenter"),
    ("udg_QuestSearinoxRequirementReturn", "gg_rct_Dwarves"),
    ("udg_CullingQuest#1", HOUSES),
    ("udg_CullingQuest#2", "type:nzom type:nvil type:nvl2 type:nvlw type:nvlk " + HOUSES),
    ("udg_CullingQuest#3", "type:nzom type:nvil type:nvl2 type:nvlw type:nvlk " + HOUSES),
    ("udg_QuestReqFrostmourne", "gg_rct_FrostmourneArthasTakesSword"),
    ("udg_QuestAssassinationReqKill", "player:3"),
    ("udg_QuestSlayJailorReqSlayJailor", "gg_rct_JailorKassanGuards"),
    ("udg_QuestEscortToBloodElf", "gg_rct_BloodElfGoal"),
    # Undead
    ("udg_QuestRescueReq1", "type:nC00:0", "gg_unit_Uear_0005"),
    ("udg_QuestRescue#1", "type:nC00:0", "gg_unit_Uear_0005"),
    ("udg_QuestRescue#2", "type:nC00:0", "gg_unit_Uear_0005"),
    ("udg_QuestRescue#3", "type:nC00:0", "gg_unit_Uear_0005"),
    ("udg_ReqGetTheUrn", "gg_unit_Huth_0091 item:ktrm"),
    ("udg_GetTheUrn#2", "gg_unit_Huth_0091 item:ktrm"),
    ("udg_ElfgateReq01", "gg_rct_Elfgate_Check", "gg_rct_03Sylvanas_A"),
    ("udg_QuestGateRequirementArthas", "gg_rct_Gate_Region"),
    ("udg_QuestReqSunwellWalls", "gg_rct_CityBreach01"),
    ("udg_QuestReqSilvanus", "player:1"),
    ("udg_QuestReqArchmage01", "gg_rct_Archmage01LeashArea"),
    ("udg_QuestReqArchmage02", "gg_rct_Archmage02LeashArea"),
    ("udg_QuestReqArchmage03", "gg_rct_Archmage03LeashArea"),
    ("udg_QuestReqArchmage04", "gg_rct_Archmage04Revealer"),
    ("udg_QuestInfiltrateReq2", "gg_rct_CoastalBase_PingTarg"),
    ("udg_QuestStrikeReq", "player:1 player:2 player:6 player:10"),
    # Orc
    ("udg_QuestShipsRequirementDiscover", "gg_rct_CentaurGroup02"),
    ("udg_QuestOasisReq01", "gg_rct_Oasis01Area"),
    ("udg_QuestOasisReq02", "gg_rct_Oasis02Area"),
    ("udg_QuestOasisReq03", "gg_rct_Oasis03Area"),
    ("udg_QuestReqReturnZeppelin", "own::1"),
    ("udg_QuestLumberRequirement15000", "own::1"),
    ("udg_QuestFurbolgRequirementReturn", "gg_unit_nC00_0049"),
    ("udg_QuestReqSurvive", "gg_rct_RiverRunQuest"),
    ("udg_QuestFountainGlyph", "gg_unit_ndfl_0131"),
    ("udg_ReqCaptureGrom", "gg_unit_Opgh_0020 gg_rct_CinGrom_Grom_Pop"),
    # Night Elf
    ("udg_FurbolgReq", "gg_rct_Furbolg_01_A gg_rct_Furbolg_02_A gg_rct_Furbolg_03_A gg_rct_Furbolg_04_A "
                       "gg_rct_Furbolg_05_A gg_rct_Furbolg_06_A"),
    ("udg_QuestNightElfFleetReq01", "gg_rct_Night_Elf_Ship_01_Drop"),
    ("udg_QuestNightElfFleetReq02", "gg_rct_Night_Elf_Ship_02_Drop"),
    ("udg_QuestNightElfFleetReq03", "gg_rct_Night_Elf_Ship_03_Drop"),
]
