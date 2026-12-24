-- 기획 데이터 4개 테이블을 만들고 노션 「경제·성장 밸런스 설계서」의 확정 수치를 넣는다.
-- 다시 실행하면 네 테이블을 비우고 이 파일의 값으로 되돌린다. Supabase에서만 고친 값은 사라진다.
-- 클라이언트는 GET /tables로만 받으므로 RLS를 켜고 정책을 두지 않는다.

begin;

create table if not exists public.constants (
    key   text primary key,
    value double precision not null
);

create table if not exists public.facilities (
    id           text primary key,
    base_cost    double precision not null,
    cost_rate    double precision not null,
    effect_value double precision not null,
    adj_value    double precision not null,
    unlock_level integer not null,
    wheat_cost   double precision not null,
    material_output double precision not null,
    terrain_bonus double precision not null
);

-- 수도 업그레이드, 시설 자원, 특수 지형을 넣기 전에 만든 테이블에는 이 열들이 없다
alter table public.facilities add column if not exists unlock_level integer not null default 1;
alter table public.facilities add column if not exists wheat_cost double precision not null default 0;
alter table public.facilities add column if not exists material_output double precision not null default 0;
alter table public.facilities add column if not exists terrain_bonus double precision not null default 0;

-- 시설을 지을 때 돈과 함께 쓰는 자원. facilities.wheat_cost는 시설이 4종이던 이전 빌드만 쓴다
create table if not exists public.facility_costs (
    facility_id text not null,
    material    text not null,
    amount      double precision not null,
    primary key (facility_id, material)
);

create table if not exists public.resource_levels (
    tier   integer not null,
    level  integer not null,
    cost   double precision not null,
    income double precision not null,
    primary key (tier, level)
);

-- max_ring이 null이면 상한이 없다
create table if not exists public.resource_spawns (
    min_ring   integer not null,
    max_ring   integer,
    tier       integer not null,
    chance     double precision not null,
    guaranteed integer not null,
    primary key (min_ring, tier)
);

alter table public.constants enable row level security;
alter table public.facilities enable row level security;
alter table public.facility_costs enable row level security;
alter table public.resource_levels enable row level security;
alter table public.resource_spawns enable row level security;

-- RLS를 우회하는 것과 테이블 권한은 별개라서, 서버의 비밀 키가 읽을 권한을 명시한다
grant select on public.constants, public.facilities, public.facility_costs, public.resource_levels, public.resource_spawns to service_role;

delete from public.constants;
delete from public.facilities;
delete from public.facility_costs;
delete from public.resource_levels;
delete from public.resource_spawns;

-- influence_growth_base: 60의 5제곱근. 이웃한 내 타일이 6칸이면 1분, 1칸이면 60분이 걸린다
-- influence_facility_bonus, influence_capital_level_bonus: 시설이 있는 타일과 수도 레벨마다 더하는 영향력. 수도 몫은 influence_capital_bonus_max까지만 더한다
-- influence_neutral_bonus_rate, influence_neutral_bonus_max: 빈 타일을 점령할 때 특수 시설의 영향력 합에 곱하는 비율과 그 상한. 시설과 수도 레벨의 영향력은 빈 타일에 쓰지 않는다
-- influence_defense_rate: 빼앗기지 않으려고 버틸 때 그 타일 자신의 영향력을 더하는 비율
-- facility_refund_rate: 시설을 팔 때 마지막으로 낸 비용에서 돌려받는 비율
-- rival_*: 다른 국가의 수, 내 수도와의 거리, 타일 하나를 얻는 간격, 스스로 넓히는 한도, 타일마다의 영향력
-- defense_*: 빼앗기고 있는 타일을 지키는 데 필요한 클릭 수와, 지킨 뒤 빼앗기지 않는 시간. (자원)_cost를 쓰면 클릭하지 않고 바로 지킨다
-- event_rebellion_*: 사건이 반란일 확률과, 반란이 일어나기 시작하는 내 타일 수. rebel_expand_seconds: 반란군이 타일 하나를 얻는 간격
-- festival_*: 자원을 써서 여는 축제. 필요한 수도 레벨, 이어지는 시간, 그동안 클릭과 시설의 인구에 더하는 비율, 첫 비용, 열 때마다 비용에 곱하는 값
-- capital_(자원)_*: 수도를 올릴 때 돈과 함께 쓰는 자원. start_level로 올릴 때부터 다음 자원의 start_level 전까지 그 자원만 쓰고, 레벨마다 cost_rate를 곱한다.
--   이전 빌드는 iron과 knowledge만 읽고 다음 자원이 시작한 뒤에도 계속 쓴다
-- achievement_<지표>_<단계>: 업적의 목표. 단계는 1부터 이어지고 값은 점점 커진다. 없는 지표는 업적이 없는 것으로 본다
insert into public.constants (key, value) values
    ('start_radius', 4),
    ('population_per_click', 1),
    ('income_per_population', 0.02),
    ('expansion_population_base', 20),
    ('expansion_population_exponent', 1.9),
    ('influence_claim_seconds', 60),
    ('influence_growth_base', 2.267933155264),
    ('influence_per_tile', 1),
    ('influence_facility_bonus', 0.5),
    ('influence_capital_level_bonus', 0.05),
    ('influence_capital_bonus_max', 0.5),
    ('influence_neutral_bonus_rate', 0.25),
    ('influence_neutral_bonus_max', 0.5),
    ('influence_defense_rate', 1),
    ('facility_refund_rate', 0.5),
    ('rival_count', 2),
    ('rival_distance', 8),
    ('rival_claim_seconds', 30),
    ('rival_max_tiles', 90),
    ('rival_influence_per_tile', 1.2),
    ('defense_click_count', 100),
    ('defense_hold_seconds', 300),
    ('defense_wood_cost', 100),
    ('defense_stone_cost', 100),
    ('defense_iron_cost', 200),
    ('festival_unlock_level', 6),
    ('festival_duration_seconds', 300),
    ('festival_population_bonus', 0.5),
    ('festival_wheat_cost', 1000),
    ('festival_fish_cost', 600),
    ('festival_leather_cost', 300),
    ('festival_cost_rate', 1.5),
    ('capital_base_cost', 150),
    ('capital_cost_rate', 2.5),
    ('capital_population_bonus', 0.1),
    ('capital_wheat_start_level', 2),
    ('capital_wheat_base_cost', 20),
    ('capital_wheat_cost_rate', 2),
    ('capital_wood_start_level', 3),
    ('capital_wood_base_cost', 20),
    ('capital_wood_cost_rate', 2),
    ('capital_stone_start_level', 4),
    ('capital_stone_base_cost', 30),
    ('capital_stone_cost_rate', 2),
    ('capital_fish_start_level', 6),
    ('capital_fish_base_cost', 60),
    ('capital_fish_cost_rate', 2),
    ('capital_leather_start_level', 7),
    ('capital_leather_base_cost', 90),
    ('capital_leather_cost_rate', 2),
    ('capital_tools_start_level', 8),
    ('capital_tools_base_cost', 120),
    ('capital_tools_cost_rate', 2),
    ('capital_iron_start_level', 5),
    ('capital_iron_base_cost', 30),
    ('capital_iron_cost_rate', 2),
    ('capital_knowledge_start_level', 9),
    ('capital_knowledge_base_cost', 60),
    ('capital_knowledge_cost_rate', 2),
    ('terrain_mountain_threshold', 0.68),
    ('terrain_river_half_width', 0.06),
    ('event_interval_seconds', 60),
    ('event_duration_seconds', 30),
    ('event_reward_seconds', 20),
    ('event_reward_minimum', 20),
    ('event_storm_chance', 0.35),
    ('event_storm_facility_count', 3),
    ('event_rebellion_chance', 0.15),
    ('event_rebellion_min_tiles', 10),
    ('rebel_expand_seconds', 60),
    ('offline_max_hours', 8),
    ('offline_efficiency', 1),
    ('milestone_tiles_1', 25),
    ('milestone_tiles_2', 50),
    ('milestone_tiles_3', 100),
    ('achievement_tiles_1', 10), ('achievement_tiles_2', 25), ('achievement_tiles_3', 50), ('achievement_tiles_4', 100), ('achievement_tiles_5', 150), ('achievement_tiles_6', 200), ('achievement_tiles_7', 300), ('achievement_tiles_8', 500),
    ('achievement_map_radius_1', 6), ('achievement_map_radius_2', 8), ('achievement_map_radius_3', 10), ('achievement_map_radius_4', 12), ('achievement_map_radius_5', 15), ('achievement_map_radius_6', 20),
    ('achievement_captured_tiles_1', 1), ('achievement_captured_tiles_2', 5), ('achievement_captured_tiles_3', 10), ('achievement_captured_tiles_4', 25), ('achievement_captured_tiles_5', 50),
    ('achievement_retaken_rebel_tiles_1', 1), ('achievement_retaken_rebel_tiles_2', 5), ('achievement_retaken_rebel_tiles_3', 10), ('achievement_retaken_rebel_tiles_4', 25),
    ('achievement_defenses_1', 1), ('achievement_defenses_2', 3), ('achievement_defenses_3', 10), ('achievement_defenses_4', 25),
    ('achievement_clicks_1', 10), ('achievement_clicks_2', 100), ('achievement_clicks_3', 500), ('achievement_clicks_4', 1000), ('achievement_clicks_5', 2500), ('achievement_clicks_6', 5000), ('achievement_clicks_7', 10000),
    ('achievement_population_1', 100), ('achievement_population_2', 1000), ('achievement_population_3', 10000), ('achievement_population_4', 100000), ('achievement_population_5', 1000000), ('achievement_population_6', 10000000),
    ('achievement_earned_money_1', 1000), ('achievement_earned_money_2', 10000), ('achievement_earned_money_3', 100000), ('achievement_earned_money_4', 1000000), ('achievement_earned_money_5', 10000000), ('achievement_earned_money_6', 100000000),
    ('achievement_held_money_1', 1000), ('achievement_held_money_2', 10000), ('achievement_held_money_3', 100000), ('achievement_held_money_4', 1000000), ('achievement_held_money_5', 10000000),
    ('achievement_income_1', 10), ('achievement_income_2', 100), ('achievement_income_3', 1000), ('achievement_income_4', 10000), ('achievement_income_5', 100000),
    ('achievement_capital_level_1', 2), ('achievement_capital_level_2', 4), ('achievement_capital_level_3', 6), ('achievement_capital_level_4', 8), ('achievement_capital_level_5', 10), ('achievement_capital_level_6', 12), ('achievement_capital_level_7', 15), ('achievement_capital_level_8', 20),
    ('achievement_facilities_1', 1), ('achievement_facilities_2', 5), ('achievement_facilities_3', 10), ('achievement_facilities_4', 25), ('achievement_facilities_5', 50), ('achievement_facilities_6', 100),
    ('achievement_facility_kinds_1', 3), ('achievement_facility_kinds_2', 5), ('achievement_facility_kinds_3', 8), ('achievement_facility_kinds_4', 10), ('achievement_facility_kinds_5', 13), ('achievement_facility_kinds_6', 18),
    ('achievement_special_facilities_1', 1), ('achievement_special_facilities_2', 2), ('achievement_special_facilities_3', 3), ('achievement_special_facilities_4', 5), ('achievement_special_facilities_5', 8),
    ('achievement_developed_tiles_1', 1), ('achievement_developed_tiles_2', 5), ('achievement_developed_tiles_3', 10), ('achievement_developed_tiles_4', 25), ('achievement_developed_tiles_5', 50),
    ('achievement_maxed_tiles_1', 1), ('achievement_maxed_tiles_2', 5), ('achievement_maxed_tiles_3', 10), ('achievement_maxed_tiles_4', 25), ('achievement_maxed_tiles_5', 50),
    ('achievement_festivals_1', 1), ('achievement_festivals_2', 3), ('achievement_festivals_3', 5), ('achievement_festivals_4', 10),
    ('achievement_supplies_1', 1), ('achievement_supplies_2', 10), ('achievement_supplies_3', 25), ('achievement_supplies_4', 50), ('achievement_supplies_5', 100),
    ('achievement_storm_repairs_1', 1), ('achievement_storm_repairs_2', 10), ('achievement_storm_repairs_3', 25), ('achievement_storm_repairs_4', 50),
    ('achievement_rebellions_1', 1), ('achievement_rebellions_2', 3), ('achievement_rebellions_3', 10), ('achievement_rebellions_4', 25),
    ('achievement_farm_1', 1), ('achievement_farm_2', 5), ('achievement_farm_3', 10),
    ('achievement_lumberyard_1', 1), ('achievement_lumberyard_2', 5), ('achievement_lumberyard_3', 10),
    ('achievement_temple_1', 1), ('achievement_temple_2', 5), ('achievement_temple_3', 10),
    ('achievement_quarry_1', 1), ('achievement_quarry_2', 5), ('achievement_quarry_3', 10),
    ('achievement_market_1', 1), ('achievement_market_2', 5), ('achievement_market_3', 10),
    ('achievement_mine_1', 1), ('achievement_mine_2', 5), ('achievement_mine_3', 10),
    ('achievement_fishery_1', 1), ('achievement_fishery_2', 5), ('achievement_fishery_3', 10),
    ('achievement_ranch_1', 1), ('achievement_ranch_2', 5), ('achievement_ranch_3', 10),
    ('achievement_smithy_1', 1), ('achievement_smithy_2', 5), ('achievement_smithy_3', 10),
    ('achievement_library_1', 1), ('achievement_library_2', 5), ('achievement_library_3', 10),
    ('achievement_wheat_1', 100), ('achievement_wheat_2', 1000), ('achievement_wheat_3', 10000),
    ('achievement_wood_1', 100), ('achievement_wood_2', 1000), ('achievement_wood_3', 10000),
    ('achievement_stone_1', 100), ('achievement_stone_2', 1000), ('achievement_stone_3', 10000),
    ('achievement_iron_1', 100), ('achievement_iron_2', 1000), ('achievement_iron_3', 10000),
    ('achievement_fish_1', 100), ('achievement_fish_2', 1000), ('achievement_fish_3', 10000),
    ('achievement_leather_1', 100), ('achievement_leather_2', 1000), ('achievement_leather_3', 10000),
    ('achievement_tools_1', 100), ('achievement_tools_2', 1000), ('achievement_tools_3', 10000),
    ('achievement_knowledge_1', 100), ('achievement_knowledge_2', 1000), ('achievement_knowledge_3', 10000);

-- effect_value: 농장·어장·목장·도서관 초당 인구, 신전 클릭당 인구, 시장·대장간 돈 수입에 더하는 비율, 광산 이웃 자원 수입에 더하는 비율. 벌목장과 채석장은 쓰지 않는다
-- adj_value: 신전 수도 인접 배수, 시장 인접한 개발된 자원 1개당 더하는 값. 나머지는 이웃 1개당 효과와 생산에 더하는 비율이고
--            농장과 목장은 농장, 벌목장은 나무, 대장간은 광산, 도서관은 신전을 센다. 광산, 채석장, 어장은 쓰지 않는다
-- 요새, 등대, 피라미드는 종류마다 하나만 짓는 특수 시설이다. effect_value는 범위 안의 내 타일마다 더하는 영향력, adj_value는 범위(칸)이고 0이면 영토 전체다
-- unlock_level: 지을 수 있는 가장 낮은 수도 레벨
-- wheat_cost: 시설이 4종이던 이전 빌드가 쓰는 밀 비용. 지금 빌드는 facility_costs를 쓴다
-- material_output: 하나가 1초에 만드는 자원의 양. 신전과 시장은 쓰지 않는다
-- terrain_bonus: 농장과 어장은 강, 광산과 채석장은 산 위에 지으면 효과와 생산에 더하는 비율. 나머지는 쓰지 않는다
insert into public.facilities (id, base_cost, cost_rate, effect_value, adj_value, unlock_level, wheat_cost, material_output, terrain_bonus) values
    ('farm',       100,  1.5, 1,    0.25, 1, 0,  1, 0.5),
    ('lumberyard', 150,  1.5, 0,    0.25, 2, 0,  1, 0),
    ('temple',     200,  1.5, 1,    2,    2, 30, 0, 0),
    ('quarry',     300,  1.5, 0,    0,    3, 0,  1, 1),
    ('market',     400,  1.5, 0.25, 0.05, 3, 60, 0, 0),
    ('mine',       600,  1.5, 0.5,  0,    4, 90, 1, 1),
    ('fishery',    900,  1.5, 5,    0,    5, 0,  1, 0.5),
    ('ranch',      1800, 1.5, 3,    0.25, 6, 0,  1, 0),
    ('smithy',     3500, 1.5, 0.05, 0.25, 7, 0,  1, 0),
    ('library',    7500, 1.5, 5,    0.25, 8, 0,  1, 0),
    ('fortress',   12000,  1, 2,   1, 6,  0, 0, 0),
    ('lighthouse', 40000,  1, 1,   3, 8,  0, 0, 0),
    ('pyramid',    150000, 1, 0.5, 0, 10, 0, 0, 0),
    ('sphinx', 20000, 1, 1, 2, 7, 0, 0, 0),
    ('outpost', 1000, 1, 0, 0, 3, 0, 0, 0),
    ('survey_office', 2000, 1, 0, 0, 4, 0, 0, 0),
    ('workshop', 4000, 1, 0, 0, 5, 0, 0, 0),
    ('construction_office', 8000, 1, 0, 0, 6, 0, 0, 0);

-- 돈과 같은 cost_rate로 늘어난다. 시설마다 자원의 조합이 달라야 하고, 농장은 자원을 쓰지 않으며, 스스로 만드는 자원은 쓸 수 없다
insert into public.facility_costs (facility_id, material, amount) values
    ('lumberyard', 'wheat',   20),
    ('temple',     'wood',    30),
    ('quarry',     'wheat',   30),
    ('quarry',     'wood',    30),
    ('market',     'wood',    40),
    ('market',     'stone',   20),
    ('mine',       'stone',   60),
    ('fishery',    'wood',    60),
    ('fishery',    'iron',    20),
    ('ranch',      'wheat',   200),
    ('ranch',      'fish',    60),
    ('smithy',     'stone',   200),
    ('smithy',     'iron',    100),
    ('library',    'leather', 120),
    ('library',    'tools',   80),
    ('fortress',   'wood',    150),
    ('fortress',   'stone',   150),
    ('fortress',   'iron',    80),
    ('lighthouse', 'wood',    300),
    ('lighthouse', 'tools',   60),
    ('pyramid',    'stone',   600),
    ('pyramid',    'knowledge', 100),
    ('sphinx', 'wheat', 300),
    ('sphinx', 'stone', 200),
    ('sphinx', 'iron', 100),
    ('outpost', 'wheat', 40),
    ('outpost', 'stone', 20),
    ('survey_office', 'wheat', 60),
    ('survey_office', 'wood', 60),
    ('survey_office', 'stone', 60),
    ('workshop', 'wheat', 100),
    ('workshop', 'iron', 40),
    ('construction_office', 'wheat', 150),
    ('construction_office', 'wood', 150),
    ('construction_office', 'iron', 80);

insert into public.resource_levels (tier, level, cost, income) values
    (1, 1, 80,    1),
    (1, 2, 320,   3),
    (1, 3, 1280,  9),
    (2, 1, 320,   4),
    (2, 2, 1280,  12),
    (2, 3, 5120,  36),
    (3, 1, 1200,  15),
    (3, 2, 4800,  45),
    (3, 3, 19200, 135);

-- 심사가 시작된 뒤에는 바꾸지 않는다. 이미 만든 지도의 자원 위치가 달라진다. constants의 terrain_ 두 값도 같다
insert into public.resource_spawns (min_ring, max_ring, tier, chance, guaranteed) values
    (1, 1,    1, 0.15, 1),
    (2, 3,    1, 0.15, 0),
    (3, 3,    2, 0.10, 0),
    (4, null, 1, 0.14, 0),
    (4, null, 2, 0.10, 0),
    (4, null, 3, 0.05, 0);

commit;
