import streamlit as st
from streamlit_gsheets import GSheetsConnection
import pandas as pd

st.set_page_config(page_title="Gestor de Compras", layout="wide")
conn = st.connection("gsheets", type=GSheetsConnection)

# --- INICIALIZAÇÃO E LIMPEZA ---
def carregar_dados():
    # Lê as duas abas
    df = conn.read(worksheet="Lista Atual", ttl=5)
    df_h = conn.read(worksheet="Histórico", ttl=5)
    
    # Limpa espaços nos nomes das colunas
    df.columns = df.columns.str.strip()
    df_h.columns = df_h.columns.str.strip()
    
    return df, df_h

if "df" not in st.session_state or "historico" not in st.session_state:
    st.session_state.df, st.session_state.historico = carregar_dados()
if "temp_list" not in st.session_state:
    st.session_state.temp_list = []

st.title("🛒 Gestor de Compras")
tab1, tab2, tab3 = st.tabs(["➕ Adicionar", "🛍️ Lista de Mercado", "📊 Dashboard"])

# --- ABA 1: ADIÇÃO ---
with tab1:
    st.subheader("1. Adicionar Produtos")
    
    prods_atuais = st.session_state.df['Produto'].dropna().unique().tolist()
    prods_historico = st.session_state.historico['Produto'].dropna().unique().tolist()
    lista_produtos = sorted(list(set(prods_atuais + prods_historico)))
    
    with st.form("form_add", clear_on_submit=True):
        prod_select = st.selectbox("Selecione um produto cadastrado:", [""] + lista_produtos)
        prod_novo = st.text_input("Ou digite um produto novo:")
        qtd = st.number_input("Quantidade:", min_value=1, step=1, value=1)
        
        if st.form_submit_button("Incluir na Lista de Espera"):
            p_final = prod_novo if prod_novo else prod_select
            if p_final and not any(item['Produto'] == p_final for item in st.session_state.temp_list):
                st.session_state.temp_list.append({"Produto": p_final, "Quantidade": int(qtd), "Preço": 0.0, "Status": "Pendente"})
                st.rerun()

    if st.session_state.temp_list:
        st.table(pd.DataFrame(st.session_state.temp_list))
        if st.button("💾 GRAVAR NA LISTA OFICIAL"):
            novos = pd.DataFrame(st.session_state.temp_list)
            st.session_state.df = pd.concat([st.session_state.df, novos], ignore_index=True)
            conn.update(worksheet="Lista Atual", data=st.session_state.df)
            st.session_state.temp_list = []
            st.rerun()

# --- ABA 2: MERCADO (COM ROLAGEM E RODAPÉ FIXO) ---
with tab2:
    st.subheader("2. Executar Compras")
    
    # Calcula o total antes de renderizar para usar no rodapé
    total_compra = st.session_state.df.loc[st.session_state.df['Status'] == 'Comprado', 'Preço'].astype(float).sum()
    
    # Cria uma caixa com altura fixa e barra de rolagem para os produtos
    cx_rolagem = st.container(height=450)
    
    with cx_rolagem:
        for i, row in st.session_state.df.iterrows():
            cols = st.columns([2, 1, 1, 1, 1])
            cols[0].write(f"**{row['Produto']}**")
            q = cols[1].number_input("Qtd", min_value=1, step=1, value=int(row['Quantidade']), key=f"q{i}")
            p_unit = cols[2].number_input("Preço Un.", value=float(row['Preço'])/max(1, float(row['Quantidade'])), format="%.2f", key=f"p{i}")
            subtotal = q * p_unit
            cols[3].write(f"**R$ {subtotal:,.2f}**")
            
            texto_botao = "✅ Comprado" if row['Status'] == "Comprado" else "🛒 Comprar"
            if cols[4].button(texto_botao, key=f"b{i}"):
                st.session_state.df.loc[i, ["Quantidade", "Preço", "Status"]] = [int(q), subtotal, "Comprado"]
                conn.update(worksheet="Lista Atual", data=st.session_state.df)
                st.rerun()

    # --- RODAPÉ FIXO (FORA DA CAIXA DE ROLAGEM) ---
    st.divider()
    col_rodape1, col_rodape2 = st.columns([1, 1])
    
    with col_rodape1:
        st.metric("TOTAL DA COMPRA", f"R$ {total_compra:,.2f}")
        
    with col_rodape2:
        st.write("") # Espaço para alinhar verticalmente com a métrica
        if st.button("💾 GRAVAR E FINALIZAR HISTÓRICO", use_container_width=True):
            comprados = st.session_state.df[st.session_state.df['Status'] == 'Comprado'].copy()
            if not comprados.empty:
                comprados['Data'] = pd.Timestamp.now()
                hist_final = comprados.rename(columns={'Preço': 'Preço Pago', 'Quantidade': 'Quantidade', 'Produto': 'Produto'})
                st.session_state.historico = pd.concat([st.session_state.historico, hist_final[['Produto', 'Preço Pago', 'Quantidade', 'Data']]], ignore_index=True)
                conn.update(worksheet="Histórico", data=st.session_state.historico)
                st.session_state.df = st.session_state.df[st.session_state.df['Status'] != 'Comprado']
                conn.update(worksheet="Lista Atual", data=st.session_state.df)
                st.rerun()

# --- ABA 3: DASHBOARD ---
with tab3:
    st.subheader("Análise Mensal")
    if not st.session_state.historico.empty:
        df_h = st.session_state.historico.copy()
        df_h['Data'] = pd.to_datetime(df_h['Data'], format='mixed')
        df_h['Mes'] = df_h['Data'].dt.strftime('%m/%Y')
        pivot = df_h.pivot_table(index='Produto', columns='Mes', values=['Preço Pago', 'Quantidade'], 
                                 aggfunc='sum', margins=True, margins_name="TOTAL").fillna(0)
        st.dataframe(pivot, use_container_width=True)