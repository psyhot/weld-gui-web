# Weld GUI v2 – Node/Element 입력식
- Nodes: (id, x, y)  — XY(in) 평면
- Elements: (id, i, j) — i, j는 Node id (표시는 1-based, 내부 계산은 0-based)
- CSV Import/Export 지원

## 실행
pip install -r requirements.txt
python main.py

## CSV 예시
# Nodes: id,x,y
1,0,0
2,10,0
3,0,10

# Elements: id,i,j (1-based)
E1,1,2
E2,1,3