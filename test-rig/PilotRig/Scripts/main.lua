-- Test rig: two armed ships for the AI companion to lead, and raiders on a timer.
game.on("start", function()
  if store.done then return end
  store.done = true
  print("rig lancer " .. tostring(game.give_ship("Lancer", "player")))
  print("rig kestrel " .. tostring(game.give_ship("Kestrel", "player")))
end)
game.every(5, function()
  local t = game.time()
  store.next_wave = store.next_wave or 90
  if t < store.next_wave then return end
  store.next_wave = t + 300
  for i = 1, 6 do
    local id, why = game.spawn_ship{ faction = "RedJackals", class = "Reaper", near = "player", free = true }
    print("rig raider " .. tostring(id) .. " " .. tostring(why))
  end
end)
