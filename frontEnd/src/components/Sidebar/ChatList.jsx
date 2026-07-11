import ChatItem from './ChatItem'

function ChatList({ chats, activeChatId, onSelectChat }) {
  return (
    <div className="flex min-h-0 flex-1 flex-col gap-2 overflow-y-auto px-1 pb-4">
      {chats.map((chat) => (
        <ChatItem
          key={chat.id}
          chat={chat}
          isActive={chat.id === activeChatId}
          onClick={() => onSelectChat(chat.id)}
        />
      ))}
    </div>
  )
}

export default ChatList
