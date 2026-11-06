let energyChart=null;

function renderEnergyChart(hourlyLoad,stacked,critical){

const canvas=document.getElementById("hourlyPowerChart");

if(!canvas) return;

const ctx=canvas.getContext("2d");

if(energyChart){
energyChart.destroy();
}

const labels=Array.from({length:24},(_,i)=>i);

const datasets=[];

const colors=[
"#2196f3",
"#ff9800",
"#4caf50",
"#9c27b0",
"#e91e63",
"#009688"
];

let i=0;

Object.keys(stacked).forEach(type=>{

datasets.push({

type:"bar",
label:type,
data:stacked[type],
backgroundColor:colors[i%colors.length],
stack:"load"

});

i++;

});

datasets.push({

type:"line",
label:"پیک همزمانی",

data:hourlyLoad,

borderColor:"#e53935",
borderWidth:3,
fill:false,
pointRadius:2,
tension:0.35

});

const annotations={};

critical.forEach(h=>{

annotations["c"+h]={

type:"box",

xMin:h-0.5,
xMax:h+0.5,

backgroundColor:"rgba(255,0,0,0.08)",
borderWidth:0

};

});

energyChart=new Chart(ctx,{

data:{
labels:labels,
datasets:datasets
},

options:{

responsive:true,
maintainAspectRatio:false,

interaction:{
mode:"index",
intersect:false
},

plugins:{

legend:{
position:"top"
},

tooltip:{
callbacks:{
title:(ctx)=>"ساعت "+ctx[0].label
}
},

annotation:{
annotations:annotations
}

},

scales:{

x:{
title:{
display:true,
text:"ساعت شبانه‌روز"
}
},

y:{
beginAtZero:true,
title:{
display:true,
text:"توان (وات)"
}
}

}

}

});

}
