const Examples = (() => {
  const ledge = {
    goal:'Let a late jump still clear the gap when the player presses just after walking off a ledge.',
    preserve:'Keep jump height, gravity and grounded input timing unchanged.',
    exclusions:'No air jump or input buffering before landing.',target:'Fixed-step controller at 60 Hz, desktop and gamepad',
    inputs:'Jump pressed this tick', states:'Falling, Rising, Grounded', resources:'One grace token on walk-off',
    tuning:'0–5 simulation ticks after leaving ground, inclusive',interactions:'Consume the token on a successful jump. Clear it on knockback.',
    recovery:'Landing re-arms the token. Reject a second press in the air.',feedback:'Play takeoff once on success.',
    accessibility:'Support a remapped jump button.',performance:'No new allocations in the fixed update.',
    rollback:'Set the grace window to zero and replay the baseline.',
    rules:[
      {id:'R1',owner:'Player',state:'Falling',trigger:'Jump pressed with token',guard:'Range',metric:'Time off ledge',unit:'ticks',min:'0',max:'5',result:'Consume token and start jump',exit:'Rising'},
      {id:'R2',owner:'Player',state:'Falling',trigger:'Jump pressed with token',guard:'Range',metric:'Time off ledge',unit:'ticks',min:'6',max:'60',result:'Reject jump and expire token',exit:'Falling'}
    ],
    checks:[5,6].map((tick,i)=>({id:'C'+(i+1),rule:'R'+(i+1),given:'The character walked off a ledge at tick 0 with one token',
      when:'Jump is pressed at tick '+tick,then:i?'No jump starts':'Exactly one jump starts',threshold:String(i?0:1),
      unit:'jump starts',conditions:'Fixed 60 Hz, no contact before tick 7'}))
  };
  const vent = {
    goal:'Give the pilot a short, readable chance to vent the drill before it overheats.',
    preserve:'Keep rock yield and drill speed fixed.',states:'Drilling, Cooling, Locked',
    inputs:'Press vent',resources:'Heat from 0 to 100%',tuning:'Vent at 80–99% heat. Lock at 100%.',
    recovery:'At 30% heat unlock and return control to the pilot.',feedback:'Retract the bit and play a short hiss.',
    accessibility:'Pair the heat color with a numbered gauge and a shape change.',
    rules:[{id:'R1',owner:'Drill',state:'Drilling',trigger:'Press vent',guard:'Range',metric:'Heat',unit:'%',min:'80',max:'99',result:'Stop drilling and open cooling fins',exit:'Cooling'}],
    checks:[{id:'C1',rule:'R1',given:'The drill is running at 99% heat',when:'The pilot taps vent',then:'The fins open before the next heat tick',
      comparator:'≤',threshold:'1',unit:'ticks',conditions:'Hold drill input throughout the test.'}]
  };
  return {ledge,vent};
})();
