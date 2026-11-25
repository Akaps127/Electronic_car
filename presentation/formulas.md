# 슬라이드 수식 모음

장마다 넣을 수식을 두 가지 형태로 적었다.
- **LaTeX**: PowerPoint 수식 편집기(삽입 → 수식 → LaTeX 형식)에 붙여 넣는다.
- **말로**: 수식 아래 한 줄 설명으로 쓴다.

## 2장. 건강도와 등급
```latex
\mathrm{SOH} = \frac{Q_{\text{현재}}}{Q_{\text{정격}}}
```
```latex
g(\mathrm{SOH}) = \begin{cases} \text{재제조} & \mathrm{SOH} \ge 0.85 \\ \text{재사용} & 0.60 \le \mathrm{SOH} < 0.85 \\ \text{재활용} & \mathrm{SOH} < 0.60 \end{cases}
```
말로: 건강도 = 지금 담을 수 있는 용량 ÷ 새것일 때 용량.

## 3장. 정밀검사 처리량
```latex
\text{처리량} = 2\,\text{대} \times 2\,\text{회/일} \approx 4\,\text{개/일} \quad (\text{이론 } 6 \times \mathrm{OEE}\ 0.667)
```

## 5장. 전부 정밀검사하면 필요한 체임버
```latex
N_{\text{체임버}} = \frac{295\,\text{개/일} \times 8\,\text{h}}{24\,\text{h} \times 0.667} \approx 147\,\text{대}
```

## 8장. 범위 예측과 팩 건강도
```latex
C(x) = \left[\, \hat q_{0.05}(x) - \hat Q,\ \hat q_{0.95}(x) + \hat Q \,\right]
```
```latex
E_i = \max\{\hat q_{0.05}(x_i) - y_i,\ y_i - \hat q_{0.95}(x_i)\}, \qquad \hat Q = E_{(\lceil (1-\alpha)(n+1) \rceil)},\ \alpha = 0.1
```
```latex
S_{\text{팩}} = \min_{m=1,\dots,24} \left( \mu + \varepsilon_m \right), \qquad \varepsilon_m \sim N(0,\ 0.023^2)
```
말로: 범위는 보정용 배터리에서 잰 이탈 거리만큼 넓힌다. 팩 건강도는 가장 약한 모듈이 정한다.

## 9장. 판매 가치와 정보가치
```latex
V_g(S) = \begin{cases} kWh \cdot S \cdot v_g & g \le g^{*}(S) \\ kWh \cdot S \cdot v_g - \left[ kWh \cdot S \cdot (v_g - v_{g^{*}}) + 450 \right] & g > g^{*}(S) \end{cases}
```
```latex
u_0 = \max_{g \in \mathcal{A}} \mathbb{E}\left[V_g(S)\right], \qquad \mathcal{A} = \{\, g : P\left(g^{*}(S) \ge g\right) \ge 0.95 \,\}
```
```latex
\mathrm{VOI} = \mathbb{E}\left[\max_g V_g(S)\right] - u_0
```
말로: 정보가치 = 검사 후 최선 판정의 기대 가치 − 지금 최선 판정의 가치. g*(S)는 실제 등급, v는 kWh당 등급 단가.

## 9장·11장. 판정 규칙
```latex
\text{1단계: } \mathrm{VOI} > c_{\text{정밀}} = \$26.1 \qquad\qquad \text{최종: } \mathrm{VOI} > c_{\text{정밀}} + \lambda
```

## 10장. 쌓이는 양
```latex
\Delta Q_{\text{일}} = \text{하루 도착} - \text{하루 처리}
```

## 11장. 2단계 확률계획과 쌍대값
```latex
\max_{x \ge 0}\ -c^{\top}x + \mathbb{E}_{\xi}\left[ Q(x,\xi) \right]
```
```latex
Q(x,\xi) = \max_{y \ge 0} \sum_t \left( \text{검사 순이득}_t - \text{보관비}_t \right) \quad \text{s.t.} \quad \text{검사 수}_t \le \text{설비 능력}(x) \;\; [\lambda_t]
```
```latex
\mathbb{E}_{\xi}[\,\cdot\,] \approx \frac{1}{N}\sum_{s=1}^{N} (\,\cdot\,)_s, \qquad N = 50 \ \ (\text{SAA})
```
말로: 설비 능력 제약의 쌍대값 λ = 정밀검사 자리 하나의 값.

## 11장 작은 상자. 분해 최적화 (다중선택 배낭)
```latex
\max \sum_i \sum_l w_{il} z_{il} \quad \text{s.t.} \quad \sum_l z_{il} = 1\ \ \forall i, \qquad \sum_i \sum_l \tau_l z_{il} \le H \cdot W, \qquad z_{il} \in \{0,1\}
```
말로: 팩마다 분해 수준(통째 / 모듈 / 셀) 하나를 고르고, 작업 시간 합이 근무시간 × 작업자 수를 넘지 않게 한다.

## 12장. 하루 순이익
```latex
\text{하루 순이익} = \frac{1}{T}\left[ \sum V - \sum c_{\text{검사}} - 5.5 \cdot \text{보관 일수} - 450 \cdot \text{외부 위탁 건수} \right]
```
(오판정 벌금은 V 안에 들어 있다. 9장 식 참고)

## 13장. 검증
```latex
L = \lambda_{\text{도착}} \, W \qquad (\text{리틀 법칙})
```
```latex
W_q = \frac{C(c, a)}{c\mu - \lambda_{\text{도착}}}, \quad a = \lambda_{\text{도착}}/\mu \qquad (\text{Erlang-C})
```

## 15장. 센터 선택
```latex
j^{*} = \arg\min_{j} \left[\, \text{운송비}_{ij} + \lambda_j + \text{기대 대기 비용}_j \,\right]
```

## 17장. 요인 중요도
```latex
\text{중요도}_k = R^2_{\text{전체}} - R^2_{-k}
```
말로: 2차 응답표면에서 요인 k를 뺐을 때 설명력이 얼마나 떨어지나.
