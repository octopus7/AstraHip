float edge=length(P.xy)-830.-20.*sin(P.x*.014)-16.*cos(P.y*.016)-5.*sin(P.x*.07+P.y*.045);
return saturate(.5-edge);
