"""Original 96 BPM stereo cue. Synthesize locally at the final mix rate."""
import wave

import numpy as np
from numpy import pi, sin, exp


def write_score(destination):
    S=48000
    dur=59.50
    N=int(dur*S)
    L=N+S*6
    R=np.random.default_rng(249)
    mix=np.zeros((L,2),np.float32)
    room=np.zeros((L,2),np.float32)
    beat=.625
    bar=beat*4
    def sec(x):return np.arange(round(S*x))/S
    def hz(n):return 440*2**((n-69)/12)
    def osc(f,t):return np.sin(2*pi*f*t)
    def fade(t,a):return 1-np.exp(-t/a)
    def place(t0,x,pan=0,send=.2):
        i=int(round(t0*S)); j=max(0,-i); i=max(i,0)
        if i>=L:return
        x=x[j:j+L-i]
        for k,g in enumerate([np.sqrt((1-pan)*.5),np.sqrt((1+pan)*.5)]):
            mix[i:i+len(x),k]+=x*g
            room[i:i+len(x),k]+=x*g*send
    def noise(t,f,lo=0):
        # coloured turbulence
        n=R.standard_normal(len(t))
        a=np.fft.rfft(n);w=np.fft.rfftfreq(len(t),1/S)
        a*=np.exp(-((w/f)**2))
        if lo:a*=1-np.exp(-((w/lo)**2))
        n=np.fft.irfft(a,len(t))
        return n/np.std(n)
    def bell(at,p,vol,pan=0,decay=1.8):
        t=sec(decay*3.5+.12)
        f=hz(p)
        y=np.zeros(len(t))
        for i,(v,m,o) in enumerate([(1,1,1),(.34,2.002,.61),(.16,3.01,.49),(.13,5.031,.26),(.034,7.109,.12),(.035,8.02,.13)]):
            y+=v*osc(f*m,t+.00015*(1-exp(-t*68)))*exp(-t/(o*decay*.58))
        y+=.065*noise(t,5600,1200)*exp(-t*63)
        y*=fade(t,.005)*np.minimum(1,(t[-1]-t)*8)
        place(at,y*vol,pan,.62)
        place(at+beat*.75,y*vol*.182,-pan,.56)
    def strings(at,p,length,vol,pan,attack=.24,rich=.53,vib=1):
        t=sec(length+1.22)
        phase=2*pi*hz(p)*t+.004*hz(p)*exp(-t*10)
        env=fade(t,attack)*(.48+.52*np.sin(pi*.76*np.minimum(1,t/length)))*exp(-np.maximum(0,t-length)*3.7)
        env*=np.minimum(1,(t[-1]-t)*6)
        for j in (-1,1):
            y=0.
            a=phase*(1+j*.0022)+R.uniform(0,6.28)+.00035*hz(p)*vib*sin(2*pi*(4.45+.21*j)*t)*fade(t,.38)+.09*sin(5.1*t)
            for k in range(1,10):
                y+=sin(k*a)*((rich+.12*env)**(k-1))/(k**.48)
            place(at,.58*y*vol*env,pan+j*.20,.45)
    def low(at,p,length,vol):
        t=sec(length+.5)
        f=hz(p)
        env=fade(t,.044)*exp(-np.maximum(t-length,0)*11)*(.81+.19*exp(-t*4))
        y=osc(f,t)+.42*osc(2*f,t)+.17*osc(3*f,t)+.08*osc(4*f,t)
        place(at,env*y*vol,0,.044)
    def pluck(at,p,vol,pan=0,mute=1):
        t=sec(1.8*mute)
        a=2*pi*hz(p)*(t+.00031*(1-exp(-t*65)))
        y=sin(a)+.48*exp(-1.3*t)*sin(2.004*a)+.34*exp(-3*t)*sin(3.014*a)+.21*exp(-5*t)*sin(4.016*a)+.19*exp(-7*t)*sin(6.002*a)
        y+=.11*noise(t,3200)*exp(-42*t)
        place(at,y*vol*fade(t,.004)*exp(-4.66*t/mute),pan,.32)
    def drum(at,g=1,f=55,pan=0):
        t=sec(1.8)
        a=f*2*pi*t+8.1*(1-exp(-t*92))+4*(1-exp(-t*11))
        y=sin(a)*exp(-t*4.4)+.6*sin(1.61*a)*exp(-7.9*t)+.38*sin(2.17*a)*exp(-10*t)
        y+=.25*noise(t,550,140)*exp(-17*t)+.12*noise(t,2900,1600)*exp(-58*t)
        place(at,.44*g*fade(t,.0019)*y,pan,.42)
    def tick(at,g,pan):
        t=sec(.35)
        y=noise(t,10000,5500)*.34+.38*osc(940,t)+osc(1531,t)*.17
        place(at,.1*g*y*fade(t,.001)*exp(-39*t),pan,.55)
    def wash(at,len_,vol,high=1,fall=.42):
        t=sec(len_+fall*5)
        for sign in (-1,1):
            a=t-len_-.015*sign
            envelope=np.exp(np.minimum(a,0)*4.5/len_-np.maximum(a,0)/fall)
            y=noise(t,280,120)+.38*envelope*noise(t,1500,230)+.22*high*envelope**2*noise(t,8500,2800)
            place(at-len_,y*vol*envelope,sign*.62,.38)
    def impact(at,g=1):
        drum(at,g*1.44,49)
        drum(at+.038,g*.82,88,.26)
        wash(at,.46,.083*g,1.1,.75)
        t=sec(3.8)
        y=osc(35,t+.102*(1-exp(-t*13)))+.35*osc(70,t+.13*(1-exp(-t*11)))+.34*noise(t,120)
        place(at,.30*g*y*fade(t,.021)*exp(-1.68*t),0,.22)
    def breath(at,g):
        t=sec(2.97)
        trem=.50+.14*osc(29,t+.032*sin(4*t))+.105*osc(58,t)
        y=(noise(t,140,46)+noise(t,450,230)*.54+.18*noise(t,2500,1010))*trem
        place(at,g*y*fade(t,.08)*exp(-1.54*t),0,.54)
    # Harmony in D minor. The first bell phrase returns at the aerial shot.
    harmony={
    'D':(26,[38,45,53,57,64]),'B':(22,[34,41,50,57,62]),'C':(24,[36,43,52,55,62]),
    'F':(29,[41,48,53,57,60]),'G':(31,[43,50,53,58,62]),'A':(21,[33,40,49,55,64])}
    chart='D D B G D C B A D D B C G B C D B G A A D B C D'.split()
    intensity=[.4,.95,.92,.49,.55,.56,.67,.82,1.03,1,.79,.85,.85,1,.97,1.03,.75,.55,.74,.82,1.06,1.,1.03,.91]
    for i,h in enumerate(chart):
        a=i*bar
        base,notes=harmony[h];vel=intensity[i]
        low(a,base,2.38,.22*vel)
        for j,p in enumerate(notes):
            strings(a-.095+j*.014,p,2.12,vel*[.154,.098,.094,.080,.042][j],[-.08,.2,-.35,.4,.05][j],attack=.3 if j>0 else .16,rich=.57 if i>=12 else .46)
        if i in (1,2,4,5,6,7,8,9,10,11,12,13,14,15,16,18,19,20,21,22):
            pattern=[0,1,2,1,3,2,1,2] if i%2==0 else [0,1,3,2,4,1,3,2]
            for j,k in enumerate(pattern):
                if j in [1,5] and i in [1,2,4,5,16,18]:continue
                ttl=notes[k]+(12 if i<8 else 0)
                pluck(a+j*beat/2+R.normal(0,.004),ttl,vel*[.178,.070,.10,.14,.099,.106,.131,.061][j],.28*(-1)**j,.87)
        if i in (1,2,5,6,7,8,9,10,11,12,13,14,15,18,19,20,21,22):
            for ppp,amp,fr in [(0,1,58),(1.52,.67,88),(2,.79,64),(3.49,.42,113)]:
                if i in [2,5,6,7,18] and ppp in (2,3.49):continue
                drum(a+beat*ppp,amp*vel,fr,0 if fr<80 else (-1)**i*.29)
            for j in (.5,1,1.75,2.5,3.25):
                if i<8 and j not in (1,2.5):continue
                tick(a+beat*j,.7*vel,.44 if j>1.7 else -.44)
        if i in (7,12,18,19,22):
            for j in range(5):
                drum(a+beat*(2.74+.25*j),.33+.07*j,110-8*j,.35-j*.17)

    for at,p,v in [(0,74,.14),(.75,81,.115),(1,77,.158),(1.5,76,.105),(2,74,.13),(2.75,69,.111),(3.0,72,.10),(3.5,74,.129),(4,81,.11),(4.75,79,.112),(5,76,.129),(5.5,72,.096),(6,74,.162),(7,73,.108),(8,74,.13),(8.75,81,.084),(9,86,.093),(10,81,.106),(10.5,77,.081),(11,79,.091),(12,74,.073),(13,77,.116),(13.75,76,.074),(14,79,.087),(14.5,81,.095),(15,86,.102),(16,77,.126),(16.75,74,.093),(17,70,.107),(17.5,69,.106),(18,73,.144),(19.5,81,.126),(20,86,.155),(20.75,81,.086),(21,77,.136),(21.5,74,.103),(22,76,.139),(22.5,72,.082),(23,74,.20)]:
        bell(at*bar,p,v,.30*sin(at*1.93))
    for a,n,b in [(1,62,1.4),(2.5,57,.8),(8,57,.9),(9,62,1.25),(10.25,65,.7),(11,64,1),(12,62,.9),(13,65,.7),(14,67,.95),(15,69,1.5),(17,65,.7),(18,64,1.45),(20,69,.9),(21,70,.92),(22,67,.86),(23,62,.73)]:
        strings(a*bar,n,b*bar,.129,-.07,.36,.68)
    for i,k in [(0,.65),(1,1.04),(3,.51),(5.8,.64),(9,1),(13,.66),(15,1.13),(18,.59),(20,1.23),(23,.98)]:
        impact(i*bar,k)
    for i in [1,3,4,5.8,7,8.9,11,13,15,17,18.9,20,22,23]:
        wash(i*bar,1.48 if i!=20 else 2.31,.044 if i<17 else .051,1.45)
    breath(.05,.24);breath(2.53,.125);breath(42.51,.28)
    # Stereo reflections and a frequency-dependent concert-hall tail
    for k in (0,1):
        t=sec(3.7)
        ir=(noise(t,4700)*exp(-t*3.11)+noise(t,1300)*exp(-t*2.2)*1.48+noise(t,9500)*exp(-t*6)*.42)*fade(t,.023)
        ir*=.62/np.linalg.norm(ir)
        for delay,level in [(.029,.28),(.063,.19),(.112,-.16),(.162,.09)]:ir[int((delay+.008*k)*S)]+=level
        size=2**int(np.ceil(np.log2(len(ir)+L)))
        rv=np.fft.irfft(np.fft.rfft(room[:,k]+.14*room[:,1-k],size)*np.fft.rfft(ir,size),size)
        mix[:,k]+=rv[:L]
    x=mix[:N]
    x=np.tanh(x/np.quantile(abs(x),.9995)*1.17)*.91
    x[-int(S*1.14):]*=np.linspace(1,0,int(S*1.14))[:,None]**1.19
    x[:320]*=np.linspace(0,1,320)[:,None]
    with wave.open(str(destination),'wb') as a:
        a.setparams((2,2,S,0,'NONE','not compressed'));a.writeframes((x*29884).astype('<i2').tobytes())
