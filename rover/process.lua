--[[
  rover — custom OSM vector schema for theroot.tech
  Layers: water, public_land, waterway, transportation, railway, path, boundary
  Generated to z14; MapLibre clients overzoom to ~z21. See docs/rover.md.

  Tilemaker v3 Lua API: global way_function()/node_function(); helpers are
  bare calls — Find/Layer/Attribute/MinZoom/IsClosed (no `way:` prefix).

  Iteration knobs live here: tag membership per layer, and per-feature MinZoom.
  Restyling (colors/widths) is done in MapLibre/Maputnik and needs no rebuild;
  only changes to *what data is selected* below require regenerating tiles.
--]]

-- No point features in rover v1, so no nodes are turned into features.
node_keys = {}

-- ── classification tables ────────────────────────────────────────────────
local ROAD_MINZOOM = {
  motorway = 5, trunk = 5, primary = 7, secondary = 9,
  tertiary = 11, unclassified = 12, residential = 12,
  living_street = 13, service = 13,
}

local PATH_KINDS = {   -- footpaths/trails (the headline layer) — NOT sidewalks
  path = true, footway = true, cycleway = true,
  bridleway = true, track = true, steps = true,
}

local RAIL_MINZOOM = {
  rail = 8, light_rail = 12, subway = 12,
  tram = 12, narrow_gauge = 12, monorail = 12,
}

-- ── helpers ──────────────────────────────────────────────────────────────
-- Road class + min zoom for a highway=* value (nil if it isn't a road we map).
local function road_class(highway)
  local z = ROAD_MINZOOM[highway]
  if z then return highway, z end
  local base = highway:match("^(%a+)_link$")      -- motorway_link -> motorway
  if base and ROAD_MINZOOM[base] then return base, ROAD_MINZOOM[base] end
  return nil
end

-- Rail class + min zoom (nil for abandoned/disused/construction/etc).
local function rail_class(railway)
  local z = RAIL_MINZOOM[railway]
  if z then return railway, z end
  return nil
end

-- Public-land class from the relevant area tags (nil if not public land).
-- NOTE: the fuzziest layer, and the one to iterate most. landuse=forest is
-- deliberately excluded for now (it also covers private timberland); PAD-US
-- is the v2 authoritative upgrade.
local function public_land_class(boundary, leisure, landuse)
  if boundary == "national_park"     then return "national_park"     end
  if boundary == "protected_area"    then return "protected_area"    end
  if leisure  == "park"              then return "park"              end
  if leisure  == "nature_reserve"    then return "nature_reserve"    end
  if landuse  == "recreation_ground" then return "recreation_ground" end
  return nil
end

-- ── nodes: nothing in v1 ─────────────────────────────────────────────────
function node_function()
end

-- ── ways & multipolygon relations ────────────────────────────────────────
function way_function()
  local highway  = Find("highway")
  local railway  = Find("railway")
  local waterway = Find("waterway")
  local natural  = Find("natural")
  local water    = Find("water")
  local landuse  = Find("landuse")
  local leisure  = Find("leisure")
  local boundary = Find("boundary")

  -- roads and paths (disjoint subsets of highway=*)
  if highway ~= "" then
    local rclass, rz = road_class(highway)
    if rclass then
      Layer("transportation", false)
      Attribute("class", rclass)
      local name = Find("name"); if name ~= "" then Attribute("name", name) end
      local ref  = Find("ref");  if ref  ~= "" then Attribute("ref", ref)   end
      MinZoom(rz)
    elseif PATH_KINDS[highway] then
      local footway = Find("footway")
      if footway ~= "sidewalk" and footway ~= "crossing" then   -- trails, not sidewalks
        Layer("path", false)
        Attribute("class", highway)
        local name = Find("name");      if name ~= ""    then Attribute("name", name)        end
        local sac  = Find("sac_scale"); if sac  ~= ""    then Attribute("sac_scale", sac)    end
        local surf = Find("surface");   if surf ~= ""    then Attribute("surface", surf)     end
        MinZoom(12)
      end
    end
  end

  -- railways
  if railway ~= "" then
    local rc, rz = rail_class(railway)
    if rc then
      Layer("railway", false)
      Attribute("class", rc)
      local service = Find("service"); if service ~= "" then Attribute("service", service) end
      local name = Find("name");       if name    ~= "" then Attribute("name", name)        end
      MinZoom(rz)
    end
  end

  -- waterways (lines)
  if waterway == "river" or waterway == "canal" then
    Layer("waterway", false)
    Attribute("class", waterway)
    local name = Find("name"); if name ~= "" then Attribute("name", name) end
    MinZoom(9)
  elseif waterway == "stream" or waterway == "ditch" or waterway == "drain" then
    Layer("waterway", false)
    Attribute("class", waterway)
    MinZoom(12)
  end

  -- water bodies (areas)
  if IsClosed() and (natural == "water" or water ~= "" or landuse == "reservoir"
                     or natural == "bay" or waterway == "riverbank") then
    Layer("water", true)
    local class = "lake"
    if water == "river" or waterway == "riverbank" then class = "river"
    elseif landuse == "reservoir" or water == "reservoir" then class = "reservoir" end
    Attribute("class", class)
    local name = Find("name"); if name ~= "" then Attribute("name", name) end
  end

  -- public land (areas)
  if IsClosed() then
    local plc = public_land_class(boundary, leisure, landuse)
    if plc then
      Layer("public_land", true)
      Attribute("class", plc)
      local name = Find("name");             if name ~= "" then Attribute("name", name)                  end
      local pc   = Find("protect_class");    if pc   ~= "" then Attribute("protect_class", pc)           end
      local pt   = Find("protection_title"); if pt   ~= "" then Attribute("protection_title", pt)        end
      MinZoom(7)
    end
  end

  -- admin boundaries (v1: way-level only; proper relation handling is a TODO)
  if boundary == "administrative" then
    local al = Find("admin_level")
    if al == "4" or al == "6" then
      Layer("boundary", false)
      AttributeInteger("admin_level", tonumber(al))
      local name = Find("name"); if name ~= "" then Attribute("name", name) end
      MinZoom(al == "4" and 3 or 7)
    end
  end
end
